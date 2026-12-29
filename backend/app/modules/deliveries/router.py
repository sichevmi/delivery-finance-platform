import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from app.core.database import get_db
from app.modules.deliveries.models import (
    Delivery,
    MagnitSettings,
    Order,
    Pricing,
    Settings,
    Shift,
    X5Settings,
)
from app.modules.users.dependencies import get_current_user
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)
router = APIRouter()


# Поля смены, которые приходят ТОЛЬКО с клиента (не выводятся из заказов).
# Производные от заказов поля (orders_count, total_income, total_expenses,
# net_profit, total_distance, total_order_time_seconds) пересчитываются на
# сервере в _recalc_shift_totals и из payload смены не принимаются.
SHIFT_CLIENT_FIELDS = {
    "totalIdleDistance": "total_idle_distance",
    "durationSeconds": "duration_seconds",
}


def _shift_payload(shift: Shift) -> Dict[str, Any]:
    """Сериализация смены для ответов API."""
    return {
        "id": shift.id,
        "startTime": shift.start_time,
        "status": shift.status,
        "totalDistance": shift.total_distance,
        "totalIdleDistance": shift.total_idle_distance,
        "ordersCount": shift.orders_count,
        "durationSeconds": shift.duration_seconds,
        "totalIncome": shift.total_income,
        "totalExpenses": shift.total_expenses,
        "netProfit": shift.net_profit,
        "totalOrderTimeSeconds": shift.total_order_time_seconds,
    }


def _apply_shift_stats(shift: Shift, data: Dict[str, Any]) -> None:
    """Обновить клиентские поля смены (duration/idle) по переданным ключам.

    Производные от заказов поля из payload игнорируются — их считает сервер.
    """
    for api_key, attr in SHIFT_CLIENT_FIELDS.items():
        if api_key in data:
            setattr(shift, attr, data[api_key])


def _parse_epoch(value: float):
    """Epoch (секунды или миллисекунды) → naive UTC (или None)."""
    try:
        ts = float(value)
        # Порог: 1e11 секунд — это уже 5138 год, значит пришли миллисекунды
        # (1797993176637 мс = 2026-12-23 02:32:56.637 UTC).
        if abs(ts) >= 1e11:
            ts /= 1000.0
        dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    except (OverflowError, OSError, ValueError, TypeError):
        return None
    return dt.replace(tzinfo=None)


def _parse_dt(value: Any):
    """Парсит ISO-строку, datetime или epoch (сек/мс) в naive UTC (или None)."""
    if not value or isinstance(value, bool):
        return None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, (int, float)):
        return _parse_epoch(value)
    else:
        text = str(value).strip()
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            # Защита: битый/legacy-клиент мог прислать epoch числом в строке.
            try:
                return _parse_epoch(float(text))
            except ValueError:
                return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _iso_utc(dt: Optional[datetime]) -> Optional[str]:
    """ISO-строка UTC с offset (+00:00) для ответов API.

    В БД все naive-таймстампы — в UTC (единое правило), поэтому naive
    трактуем как UTC; aware приводим к UTC.
    """
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat()


def _local_day_range_utc(now_utc: datetime, utc_offset_minutes: int):
    """Локальный день устройства → (date, start_utc, end_utc) в naive UTC.

    В БД время naive UTC, а «сегодня» для пользователя — его локальный день:
    полночь локального дня переводится в UTC вычитанием смещения.
    """
    local_now = now_utc + timedelta(minutes=utc_offset_minutes)
    day_start = datetime(local_now.year, local_now.month, local_now.day) - timedelta(
        minutes=utc_offset_minutes
    )
    return local_now.date(), day_start, day_start + timedelta(days=1)


def _order_duration_seconds(order: Order) -> int:
    """Длительность заказа: end_at - start_at (0, если таймстампы не заполнены)."""
    if order.start_at and order.end_at:
        return max(0, int((order.end_at - order.start_at).total_seconds()))
    return 0


# ============================================================
# СТАТУСЫ ЗАКАЗА И ДОСТАВКИ
# ============================================================

ORDER_STATUSES = {"in_progress", "paused", "completed", "cancelled"}
DELIVERY_STATUSES = {"in_progress", "completed", "cancelled"}
# Незавершённые заказы — не попадают в историю/сегодняшние агрегаты
UNFINISHED_ORDER_STATUSES = ("in_progress", "paused")
DEFAULT_HISTORY_STATUSES = ("completed", "cancelled")


def _validate_order_status(status: Any) -> None:
    """Проверить статус заказа по whitelist (400 при невалидном)."""
    if status not in ORDER_STATUSES:
        raise HTTPException(status_code=400, detail=f"Недопустимый статус заказа: {status}")


def _validate_delivery_statuses(deliveries_data) -> None:
    """Проверить статусы доставок из payload (только переданные)."""
    for d_data in deliveries_data:
        d_status = d_data.get("status")
        if d_status is not None and d_status not in DELIVERY_STATUSES:
            raise HTTPException(status_code=400, detail=f"Недопустимый статус доставки: {d_status}")


def _check_order_transition(order: Order, new_status: str) -> None:
    """Проверить допустимость перехода статуса заказа.

    Терминальные статусы (completed/cancelled) необратимы: повтор того же
    статуса разрешён (идемпотентно), любой другой переход — 400.
    """
    _validate_order_status(new_status)
    current = order.status or "in_progress"
    if current == new_status:
        return
    if current == "completed":
        raise HTTPException(status_code=400, detail="Заказ уже завершён")
    if current == "cancelled":
        raise HTTPException(status_code=400, detail="Заказ уже отменён")


def _delivery_payload(delivery: Delivery) -> Dict[str, Any]:
    """Сериализация доставки для ответов API."""
    return {
        "id": delivery.id,
        "number": delivery.number,
        "weight": delivery.weight,
        "distanceToShop": delivery.distance_to_shop,
        "distanceToClient": delivery.distance_to_client,
        "paidDistanceNoBypass": delivery.paid_distance_no_bypass,
        "tip": delivery.tip or 0.0,
        "status": delivery.status,
        "startAt": _iso_utc(delivery.start_at),
        "endAt": _iso_utc(delivery.end_at),
    }


def _order_payload(order: Order, deliveries) -> Dict[str, Any]:
    """Сериализация заказа с доставками (единый формат для всех эндпоинтов)."""
    return {
        "id": order.id,
        "localId": order.local_id,
        "clientUuid": order.client_uuid,
        "shiftId": order.shift_id,
        "serviceName": order.service_name,
        "coefficient": order.coefficient,
        "deliveryNumber": order.delivery_number,
        "totalDistance": order.total_distance,
        "totalIncome": order.total_income,
        "totalExpenses": order.total_expenses,
        "netProfit": order.net_profit,
        "totalTimeSeconds": _order_duration_seconds(order),
        "shopAddress": order.shop_address,
        "status": order.status,
        "startAt": _iso_utc(order.start_at),
        "endAt": _iso_utc(order.end_at),
        "deliveries": [_delivery_payload(d) for d in deliveries],
    }


def _shift_cost_per_km(db: Session) -> float:
    """Стоимость км: топливо/100*цена + ремонт (как TripFinance.costPerKm)."""
    settings = db.query(Settings).filter(Settings.is_active).order_by(Settings.id.desc()).first()
    if not settings:
        return 0.0
    return (settings.fuel_consumption or 0.0) / 100.0 * (settings.fuel_price or 0.0) + (
        settings.repair_cost or 0.0
    )


def _recalc_shift_totals(db: Session, shift: Shift, now: datetime) -> None:
    """Пересчитать производные от заказов поля смены (единый источник истины).

    - completed: доход, счётчик заказов, расходы, пробег, время заказов;
    - cancelled: 0 дохода и 0 в счётчике, но фактические расходы/пробег/время
      остаются в смене (как в локальном учёте отмены);
    - idle-расход = total_idle_distance * cost_per_km (клиентское поле смены);
    - duration_seconds и total_idle_distance (клиентские) не трогаем.
    """
    rows = (
        db.query(
            Order.status,
            Order.total_income,
            Order.total_expenses,
            Order.total_distance,
            Order.start_at,
            Order.end_at,
        )
        .filter(
            Order.shift_id == shift.id,
            Order.status.in_(("completed", "cancelled")),
        )
        .all()
    )

    completed_count = 0
    total_income = 0.0
    order_expenses = 0.0
    total_distance = 0.0
    order_time = 0
    for status, income, expenses, distance, start_at, end_at in rows:
        if status == "completed":
            completed_count += 1
            total_income += income or 0.0
        order_expenses += expenses or 0.0
        total_distance += distance or 0.0
        if start_at and end_at:
            order_time += max(0, int((end_at - start_at).total_seconds()))

    idle_expenses = round((shift.total_idle_distance or 0.0) * _shift_cost_per_km(db), 2)
    total_expenses = round(order_expenses + idle_expenses, 2)

    shift.orders_count = completed_count
    shift.total_income = round(total_income, 2)
    shift.total_expenses = total_expenses
    shift.net_profit = round(total_income - total_expenses, 2)
    shift.total_distance = round(total_distance, 2)
    shift.total_order_time_seconds = order_time
    shift.updated_at = now


def _recalc_order_shift(db: Session, order: Order, now: datetime) -> None:
    """Пересчитать смену заказа (если заказ привязан к смене)."""
    if not order.shift_id:
        return
    shift = db.query(Shift).filter(Shift.id == order.shift_id).first()
    if not shift:
        return
    _recalc_shift_totals(db, shift, now)


def _order_deliveries(db: Session, order_id: int):
    """Доставки заказа, упорядоченные по номеру."""
    return (
        db.query(Delivery)
        .filter(Delivery.order_id == order_id)
        .order_by(Delivery.number, Delivery.id)
        .all()
    )


# ============================================================
# ЭНДПОИНТЫ ДЛЯ ЗАГРУЗКИ ДАННЫХ
# ============================================================


@router.get("/sync/today")
async def get_today_data(
    utcOffsetMinutes: int = Query(0, ge=-720, le=840),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Получение данных за сегодня (день — в поясе устройства, utcOffsetMinutes)."""
    try:
        # В БД время naive UTC; «сегодня» — локальный день устройства.
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        today, day_start, day_end = _local_day_range_utc(now_utc, utcOffsetMinutes)

        shifts = (
            db.query(Shift)
            .filter(
                Shift.user_id == current_user.id,
                or_(
                    Shift.status.in_(["active", "paused"]),
                    and_(
                        Shift.created_at >= day_start,
                        Shift.created_at < day_end,
                    ),
                ),
            )
            .order_by(Shift.created_at.desc())
            .all()
        )

        active_shift_ids = [s.id for s in shifts if s.status in ["active", "paused"]]

        if active_shift_ids:
            orders = (
                db.query(Order)
                .filter(
                    Order.user_id == current_user.id,
                    Order.status.notin_(UNFINISHED_ORDER_STATUSES),
                    or_(
                        Order.shift_id.in_(active_shift_ids),
                        and_(
                            Order.start_at >= day_start,
                            Order.start_at < day_end,
                        ),
                    ),
                )
                .order_by(Order.start_at.desc())
                .all()
            )
        else:
            orders = (
                db.query(Order)
                .filter(
                    Order.user_id == current_user.id,
                    Order.status.notin_(UNFINISHED_ORDER_STATUSES),
                    and_(
                        Order.start_at >= day_start,
                        Order.start_at < day_end,
                    ),
                )
                .order_by(Order.start_at.desc())
                .all()
            )

        orders_data = []
        for order in orders:
            deliveries = _order_deliveries(db, order.id)
            orders_data.append(_order_payload(order, deliveries))

        shifts_data = []
        for s in shifts:
            duration = s.duration_seconds or 0
            order_time = s.total_order_time_seconds or 0

            if order_time == 0 and s.id:
                shift_orders = (
                    db.query(Order)
                    .filter(
                        Order.shift_id == s.id,
                        Order.status.notin_(UNFINISHED_ORDER_STATUSES),
                    )
                    .all()
                )
                for o in shift_orders:
                    order_time += _order_duration_seconds(o)

            idle_time = max(0, duration - order_time)

            shifts_data.append(
                {
                    "id": s.id,
                    "startTime": s.start_time,
                    "endTime": s.end_time,
                    "durationSeconds": duration,
                    "totalDistance": s.total_distance or 0.0,
                    "totalIdleDistance": s.total_idle_distance or 0.0,
                    "totalOrderTimeSeconds": order_time,
                    "ordersCount": s.orders_count or 0,
                    "totalIncome": s.total_income or 0.0,
                    "totalExpenses": s.total_expenses or 0.0,
                    "netProfit": s.net_profit or 0.0,
                    "status": s.status,
                    "createdAt": _iso_utc(s.created_at),
                    "totalIdleTimeSeconds": idle_time,
                    "pausedAt": s.paused_at,
                    "resumedAt": s.resumed_at,
                }
            )

        return {
            "status": "success",
            "date": today.isoformat(),
            "shifts": shifts_data,
            "orders": orders_data,
        }
    except Exception as e:
        logger.error(f"❌ Ошибка получения данных за сегодня: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/directories")
async def get_directories(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Получение всех справочников"""
    try:
        settings = (
            db.query(Settings).filter(Settings.is_active).order_by(Settings.id.desc()).first()
        )
        pricing = db.query(Pricing).filter(Pricing.is_active).order_by(Pricing.id.desc()).first()
        x5_settings = (
            db.query(X5Settings).filter(X5Settings.is_active).order_by(X5Settings.id.desc()).first()
        )
        magnit_settings = (
            db.query(MagnitSettings)
            .filter(MagnitSettings.is_active)
            .order_by(MagnitSettings.id.desc())
            .first()
        )

        return {
            "status": "success",
            "settings": (
                {
                    "id": settings.id if settings else None,
                    "fuelConsumption": settings.fuel_consumption if settings else 10.0,
                    "fuelPrice": settings.fuel_price if settings else 50.0,
                    "repairCost": settings.repair_cost if settings else 2.0,
                    "additionalCosts": settings.additional_costs if settings else 0.0,
                    "version": settings.version if settings else 1,
                    "updatedAt": (
                        settings.updated_at.isoformat()
                        if settings and settings.updated_at
                        else None
                    ),
                }
                if settings
                else None
            ),
            "pricing": (
                {
                    "id": pricing.id if pricing else None,
                    "receivingFee": pricing.receiving_fee if pricing else 50.0,
                    "deliveryFee": pricing.delivery_fee if pricing else 100.0,
                    "pricePerKg": pricing.price_per_kg if pricing else 5.0,
                    "pricePerKm": pricing.price_per_km if pricing else 10.0,
                    "baseCoefficient": pricing.base_coefficient if pricing else 1.0,
                    "version": pricing.version if pricing else 1,
                    "updatedAt": (
                        pricing.updated_at.isoformat() if pricing and pricing.updated_at else None
                    ),
                }
                if pricing
                else None
            ),
            "x5Settings": (
                {
                    "id": x5_settings.id if x5_settings else None,
                    "pickupPrice": x5_settings.pickup_price if x5_settings else 250.0,
                    "deliveryPrice": x5_settings.delivery_price if x5_settings else 150.0,
                    "perKmPrice": x5_settings.per_km_price if x5_settings else 25.0,
                    "perKgPrice": x5_settings.per_kg_price if x5_settings else 10.0,
                    "version": x5_settings.version if x5_settings else 1,
                    "updatedAt": (
                        x5_settings.updated_at.isoformat()
                        if x5_settings and x5_settings.updated_at
                        else None
                    ),
                }
                if x5_settings
                else None
            ),
            "magnitSettings": (
                {
                    "id": magnit_settings.id if magnit_settings else None,
                    "pickupPrice": magnit_settings.pickup_price if magnit_settings else 250.0,
                    "deliveryPrice": magnit_settings.delivery_price if magnit_settings else 150.0,
                    "perKmPrice": magnit_settings.per_km_price if magnit_settings else 25.0,
                    "perKgPrice": magnit_settings.per_kg_price if magnit_settings else 10.0,
                    "version": magnit_settings.version if magnit_settings else 1,
                    "updatedAt": (
                        magnit_settings.updated_at.isoformat()
                        if magnit_settings and magnit_settings.updated_at
                        else None
                    ),
                }
                if magnit_settings
                else None
            ),
        }
    except Exception as e:
        logger.error(f"❌ Ошибка получения справочников: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================
# ЭНДПОИНТЫ ДЛЯ УПРАВЛЕНИЯ СМЕНАМИ
# ============================================================


@router.post("/shifts/start")
async def start_shift(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Создать новую приостановленную смену (с защитой от дубликатов)"""
    try:
        # ===== ВАЖНО: Ищем ВСЕ активные/паузные смены =====
        existing_shifts = (
            db.query(Shift)
            .filter(Shift.user_id == current_user.id, Shift.status.in_(["active", "paused"]))
            .order_by(Shift.created_at.desc())
            .all()
        )

        if existing_shifts:
            # Оставляем самую свежую, остальные закрываем (защита от гонки)
            keep = existing_shifts[0]
            now = datetime.now(timezone.utc)
            for dup in existing_shifts[1:]:
                dup.status = "completed"
                dup.end_time = now.isoformat()
                dup.updated_at = now
                logger.warning(
                    f"⚠️ Закрыта дублирующая смена id={dup.id} (user_id={current_user.id})"
                )
            db.commit()

            return _shift_payload(keep)

        now = datetime.now(timezone.utc)

        shift = Shift(
            user_id=current_user.id,
            start_time=now.isoformat(),
            status="paused",
            total_distance=0.0,
            total_idle_distance=0.0,
            orders_count=0,
            total_income=0.0,
            total_expenses=0.0,
            net_profit=0.0,
            duration_seconds=0,
            total_order_time_seconds=0,
            created_at=now,
            updated_at=now,
        )
        db.add(shift)
        db.commit()
        db.refresh(shift)

        logger.info(f"📅 Создана новая смена id={shift.id}, status={shift.status}")

        return _shift_payload(shift)
    except Exception as e:
        logger.error(f"❌ Ошибка создания смены: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/shifts/{shift_id}/state")
async def update_shift_state(
    shift_id: int,
    request_data: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Обновить состояние смены (промежуточное сохранение)"""
    try:
        shift = (
            db.query(Shift)
            .filter(
                Shift.id == shift_id,
                Shift.user_id == current_user.id,
            )
            .first()
        )

        if not shift:
            raise HTTPException(status_code=404, detail="Смена не найдена")

        now = datetime.now(timezone.utc)

        _apply_shift_stats(shift, request_data)
        _recalc_shift_totals(db, shift, now)

        shift.updated_at = now
        db.commit()

        return {
            "status": "ok",
            "shift": {"id": shift.id, "durationSeconds": shift.duration_seconds},
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Ошибка обновления состояния смены: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/shifts/{shift_id}/pause")
async def pause_shift(
    shift_id: int,
    request_data: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Приостановить работу"""
    try:
        shift = (
            db.query(Shift)
            .filter(
                Shift.id == shift_id,
                Shift.user_id == current_user.id,
            )
            .first()
        )

        if not shift:
            raise HTTPException(status_code=404, detail="Смена не найдена")

        if shift.status not in ["active", "paused"]:
            raise HTTPException(status_code=400, detail="Смена не может быть приостановлена")

        now = datetime.now(timezone.utc)

        _apply_shift_stats(shift, request_data)
        _recalc_shift_totals(db, shift, now)

        shift.status = "paused"
        shift.paused_at = now.isoformat()
        shift.resumed_at = None
        shift.updated_at = now
        db.commit()

        logger.info(f"⏸️ Смена {shift_id} приостановлена")

        return {
            "status": "ok",
            "shift": {
                "id": shift.id,
                "status": "paused",
                "durationSeconds": shift.duration_seconds,
            },
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Ошибка приостановки смены: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/shifts/{shift_id}/resume")
async def resume_shift(
    shift_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    """Возобновить работу"""
    try:
        shift = (
            db.query(Shift)
            .filter(
                Shift.id == shift_id,
                Shift.user_id == current_user.id,
            )
            .first()
        )

        if not shift:
            raise HTTPException(status_code=404, detail="Смена не найдена")

        if shift.status != "paused":
            raise HTTPException(status_code=400, detail="Смена не приостановлена")

        now = datetime.now(timezone.utc)
        shift.status = "active"
        shift.resumed_at = now.isoformat()
        shift.paused_at = None
        shift.updated_at = now
        db.commit()

        logger.info(f"▶️ Смена {shift_id} возобновлена, duration={shift.duration_seconds} сек")

        return {"status": "ok", "shift": {"id": shift.id, "status": "active"}}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Ошибка возобновления смены: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/shifts/{shift_id}/complete")
async def complete_shift(
    shift_id: int,
    request_data: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Завершить смену с сохранением статистики"""
    try:
        shift = (
            db.query(Shift)
            .filter(
                Shift.id == shift_id,
                Shift.user_id == current_user.id,
            )
            .first()
        )
        if not shift:
            raise HTTPException(status_code=404, detail="Смена не найдена")
        if shift.status == "completed":
            raise HTTPException(status_code=400, detail="Смена уже завершена")

        now = datetime.now(timezone.utc)

        shift.status = "completed"
        shift.end_time = now.isoformat()
        shift.paused_at = None
        shift.resumed_at = None

        # Клиентские поля (duration/idle) — только если переданы; производные
        # от заказов поля пересчитываем на сервере.
        _apply_shift_stats(shift, request_data)
        _recalc_shift_totals(db, shift, now)

        shift.updated_at = now
        db.commit()
        db.refresh(shift)

        logger.info(
            f"✅ Смена завершена: id={shift_id}, duration={shift.duration_seconds} сек, "
            f"income={shift.total_income}"
        )

        return {
            "status": "ok",
            "shift": {
                "id": shift.id,
                "status": "completed",
                "durationSeconds": shift.duration_seconds,
                "totalDistance": shift.total_distance,
                "totalIdleDistance": shift.total_idle_distance,
                "totalOrderTimeSeconds": shift.total_order_time_seconds,
                "ordersCount": shift.orders_count,
                "totalIncome": shift.total_income,
                "totalExpenses": shift.total_expenses,
                "netProfit": shift.net_profit,
                "pausedAt": shift.paused_at,
                "resumedAt": shift.resumed_at,
            },
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Ошибка завершения смены: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================
# ЭНДПОИНТЫ ДЛЯ ЗАКАЗОВ С ДОСТАВКАМИ
# ============================================================


ORDER_FIELD_MAP = {
    "serviceName": "service_name",
    "coefficient": "coefficient",
    "deliveryNumber": "delivery_number",
    "totalIncome": "total_income",
    "totalExpenses": "total_expenses",
    "netProfit": "net_profit",
    "shopAddress": "shop_address",
}


def _resolve_order_timestamps(data: Dict[str, Any], now_naive: datetime, new_status: str) -> tuple:
    """Таймстампы нового заказа.

    Незавершённый заказ (in_progress/paused): end_at = None (момент завершения
    ещё не наступил), start_at = startAt или now.
    Терминальный (completed/cancelled): end_at = endAt или now, start_at =
    startAt или fallback (endAt - totalTimeSeconds / endAt).
    """
    start_at = _parse_dt(data.get("startAt"))
    if new_status in UNFINISHED_ORDER_STATUSES:
        return (start_at or now_naive), None

    end_at = _parse_dt(data.get("endAt")) or now_naive
    if start_at is None:
        legacy_total = data.get("totalTimeSeconds", 0) or 0
        if legacy_total > 0:
            start_at = end_at - timedelta(seconds=legacy_total)
        else:
            start_at = end_at
    return start_at, end_at


def _apply_order_fields(
    order: Order, data: Dict[str, Any], now_naive: datetime, new_status: str
) -> None:
    """Обновить поля существующего заказа только по переданным в payload ключам."""
    for api_key, attr in ORDER_FIELD_MAP.items():
        if api_key in data:
            setattr(order, attr, data[api_key])

    start_at = _parse_dt(data.get("startAt"))
    if start_at is not None:
        order.start_at = start_at

    if new_status in UNFINISHED_ORDER_STATUSES:
        # Незавершённый заказ: end_at всегда NULL (переданный endAt игнорируется).
        order.end_at = None
    else:
        end_at = _parse_dt(data.get("endAt"))
        if end_at is not None:
            order.end_at = end_at
        elif order.end_at is None:
            order.end_at = now_naive

    if order.start_at is None:
        legacy_total = data.get("totalTimeSeconds", 0) or 0
        base_end = order.end_at or now_naive
        if legacy_total > 0:
            order.start_at = base_end - timedelta(seconds=legacy_total)
        else:
            order.start_at = base_end


def _upsert_deliveries(db: Session, order: Order, deliveries_data, now: datetime) -> None:
    """Upsert доставок заказа по (order_id, number). Отсутствующие не удаляются.

    - статус: из payload; для новой доставки без статуса — in_progress у
      незавершённого заказа, иначе completed; при обновлении без статуса
      статус не меняется;
    - end_at: in_progress → NULL, completed/cancelled → endAt или now.
    """
    now_naive = now.replace(tzinfo=None) if now.tzinfo else now
    existing = {d.number: d for d in _order_deliveries(db, order.id)}
    order_unfinished = order.status in UNFINISHED_ORDER_STATUSES
    for d_data in deliveries_data:
        number = d_data.get("number", 0)
        payload_status = d_data.get("status")
        start_at = _parse_dt(d_data.get("startAt"))
        payload_end_at = _parse_dt(d_data.get("endAt"))
        delivery = existing.get(number)
        if delivery is None:
            d_status = payload_status or ("in_progress" if order_unfinished else "completed")
            delivery = Delivery(
                order_id=order.id,
                number=number,
                weight=d_data.get("weight", 0.0),
                distance_to_shop=d_data.get("distanceToShop", 0.0),
                distance_to_client=d_data.get("distanceToClient", 0.0),
                paid_distance_no_bypass=d_data.get("paidDistanceNoBypass"),
                tip=d_data.get("tip", 0.0),
                status=d_status,
                start_at=start_at,
                end_at=(None if d_status == "in_progress" else (payload_end_at or now_naive)),
                updated_at=now,
            )
            db.add(delivery)
            existing[number] = delivery
            continue

        if "weight" in d_data:
            delivery.weight = d_data["weight"]
        if "distanceToShop" in d_data:
            delivery.distance_to_shop = d_data["distanceToShop"]
        if "distanceToClient" in d_data:
            delivery.distance_to_client = d_data["distanceToClient"]
        if "paidDistanceNoBypass" in d_data:
            delivery.paid_distance_no_bypass = d_data["paidDistanceNoBypass"]
        if "tip" in d_data:
            delivery.tip = d_data["tip"]
        if payload_status is not None:
            delivery.status = payload_status
        if start_at is not None:
            delivery.start_at = start_at
        if delivery.status == "in_progress":
            delivery.end_at = None
        elif payload_end_at is not None:
            delivery.end_at = payload_end_at
        elif delivery.end_at is None:
            delivery.end_at = now_naive
        delivery.updated_at = now


def _recalc_order_distance(db: Session, order: Order, payload_distance: Any = None) -> None:
    """Пересчитать total_distance заказа по доставкам.

    Формула как в mobile _calculateTotalDistance: distance_to_shop первой
    доставки + сумма distance_to_client по всем доставкам. Если доставок нет
    (legacy-заказ) — fallback на переданное в payload значение.
    """
    deliveries = _order_deliveries(db, order.id)
    if deliveries:
        total = (deliveries[0].distance_to_shop or 0.0) + sum(
            (d.distance_to_client or 0.0) for d in deliveries
        )
        order.total_distance = round(total, 2)
    elif payload_distance is not None:
        order.total_distance = payload_distance


@router.post("/orders")
async def create_order(
    data: Dict[str, Any], db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    """Создать заказ или обновить существующий (upsert по clientUuid)."""
    try:
        client_uuid = data.get("clientUuid")
        if client_uuid is not None:
            client_uuid = str(client_uuid).strip() or None
        if client_uuid is not None and len(client_uuid) > 36:
            raise HTTPException(status_code=400, detail="clientUuid слишком длинный")

        requested_status = data.get("status")
        if requested_status is not None:
            _validate_order_status(requested_status)

        deliveries_data = data.get("deliveries", []) or []
        _validate_delivery_statuses(deliveries_data)

        now = datetime.now(timezone.utc)
        now_naive = now.replace(tzinfo=None)

        order = None
        if client_uuid:
            order = (
                db.query(Order)
                .filter(Order.user_id == current_user.id, Order.client_uuid == client_uuid)
                .first()
            )

        created = False
        old_status = None
        if order is None:
            # ---- создание нового заказа ----
            # Legacy-клиент (без clientUuid) создаёт сразу завершённый заказ
            new_status = requested_status or ("completed" if client_uuid is None else "in_progress")
            _validate_order_status(new_status)

            shift = (
                db.query(Shift)
                .filter(
                    Shift.user_id == current_user.id,
                    Shift.status == "active",
                )
                .first()
            )
            if not shift:
                raise HTTPException(status_code=400, detail="Нет активной смены")

            order_start_at, order_end_at = _resolve_order_timestamps(data, now_naive, new_status)
            order = Order(
                user_id=current_user.id,
                shift_id=shift.id,
                client_uuid=client_uuid,
                service_name=data.get("serviceName", "Заказ"),
                coefficient=data.get("coefficient", 1.0),
                delivery_number=data.get("deliveryNumber", 1),
                total_distance=data.get("totalDistance", 0.0),
                total_income=data.get("totalIncome", 0.0),
                total_expenses=data.get("totalExpenses", 0.0),
                net_profit=data.get("netProfit", 0.0),
                shop_address=data.get("shopAddress", ""),
                status=new_status,
                start_at=order_start_at,
                end_at=order_end_at,
                updated_at=now,
            )
            db.add(order)
            try:
                db.commit()
                db.refresh(order)
                created = True
            except IntegrityError:
                # Гонка: параллельный запрос уже создал заказ с этим clientUuid
                db.rollback()
                order = (
                    db.query(Order)
                    .filter(Order.user_id == current_user.id, Order.client_uuid == client_uuid)
                    .first()
                )
                if order is None:
                    logger.error(f"❌ Не удалось создать заказ client_uuid={client_uuid}")
                    raise HTTPException(status_code=500, detail="Не удалось создать заказ")

        if not created:
            # ---- обновление существующего заказа ----
            old_status = order.status or "in_progress"
            new_status = requested_status or old_status
            _validate_order_status(new_status)
            _check_order_transition(order, new_status)
            _apply_order_fields(order, data, now_naive, new_status)
            order.status = new_status

        _upsert_deliveries(db, order, deliveries_data, now)

        order.updated_at = now
        db.flush()
        # total_distance — из доставок (fallback на payload только для legacy без доставок).
        _recalc_order_distance(db, order, data.get("totalDistance"))
        # Смена — пересчёт из заказов (идемпотентно: completed → доход/счётчик,
        # cancelled → только расходы/пробег/время).
        db.flush()
        _recalc_order_shift(db, order, now)
        db.commit()
        db.refresh(order)

        deliveries = _order_deliveries(db, order.id)
        logger.info(
            f"✅ Заказ {'создан' if created else 'обновлён'}: id={order.id}, "
            f"status={order.status}, доставок={len(deliveries)}"
        )

        return _order_payload(order, deliveries)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Ошибка создания заказа: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/orders/{order_id}/complete")
async def complete_order(
    order_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    """Завершить заказ"""
    try:
        order = (
            db.query(Order)
            .filter(
                Order.id == order_id,
                Order.user_id == current_user.id,
            )
            .first()
        )
        if not order:
            raise HTTPException(status_code=404, detail="Заказ не найден")
        if order.status == "completed":
            raise HTTPException(status_code=400, detail="Заказ уже завершён")
        if order.status == "cancelled":
            raise HTTPException(status_code=400, detail="Заказ уже отменён")

        now = datetime.now(timezone.utc)
        now_naive = now.replace(tzinfo=None)
        order.status = "completed"
        if order.end_at is None:
            order.end_at = now_naive
        order.updated_at = now

        db.flush()
        _recalc_order_shift(db, order, now)

        db.commit()
        db.refresh(order)

        return {"status": "ok", "order": {"id": order.id, "status": "completed"}}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Ошибка завершения заказа: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/orders")
async def list_orders(
    status: Optional[str] = Query(
        None,
        description="CSV статусов (in_progress,paused,completed,cancelled). "
        "По умолчанию — история: completed,cancelled",
    ),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Список заказов пользователя с фильтром по статусам и пагинацией."""
    try:
        if status:
            statuses = [s.strip() for s in status.split(",") if s.strip()]
            if not statuses:
                raise HTTPException(status_code=400, detail="Пустой фильтр статусов")
            for s in statuses:
                _validate_order_status(s)
        else:
            statuses = list(DEFAULT_HISTORY_STATUSES)

        query = db.query(Order).filter(Order.user_id == current_user.id, Order.status.in_(statuses))
        total = query.count()
        orders = (
            query.order_by(Order.start_at.desc(), Order.id.desc()).limit(limit).offset(offset).all()
        )

        deliveries_by_order: Dict[int, list] = {}
        order_ids = [o.id for o in orders]
        if order_ids:
            deliveries = (
                db.query(Delivery)
                .filter(Delivery.order_id.in_(order_ids))
                .order_by(Delivery.number, Delivery.id)
                .all()
            )
            for d in deliveries:
                deliveries_by_order.setdefault(d.order_id, []).append(d)

        return {
            "status": "success",
            "total": total,
            "limit": limit,
            "offset": offset,
            "orders": [_order_payload(o, deliveries_by_order.get(o.id, [])) for o in orders],
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Ошибка получения заказов: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/orders/{order_id}")
async def update_order_status(
    order_id: int,
    data: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Изменить статус заказа (пауза/возобновление/отмена/завершение)."""
    try:
        new_status = data.get("status")
        if new_status is None:
            raise HTTPException(status_code=400, detail="Не указан статус")
        _validate_order_status(new_status)

        order = (
            db.query(Order)
            .filter(
                Order.id == order_id,
                Order.user_id == current_user.id,
            )
            .first()
        )
        if not order:
            raise HTTPException(status_code=404, detail="Заказ не найден")

        old_status = order.status or "in_progress"
        _check_order_transition(order, new_status)

        if old_status == new_status:
            # Идемпотентный повтор: без изменений и без повторного начисления
            return _order_payload(order, _order_deliveries(db, order.id))

        now = datetime.now(timezone.utc)
        now_naive = now.replace(tzinfo=None)
        order.status = new_status
        if new_status in UNFINISHED_ORDER_STATUSES:
            order.end_at = None
        elif new_status == "completed":
            if order.end_at is None:
                order.end_at = now_naive
        elif new_status == "cancelled":
            # end_at — момент отмены; если уже заполнен (legacy) — не затираем.
            if order.end_at is None:
                order.end_at = now_naive
            # Незавершённые доставки отменяются вместе с заказом.
            for delivery in _order_deliveries(db, order.id):
                if delivery.status == "in_progress":
                    delivery.status = "cancelled"
                    delivery.end_at = now_naive
                    delivery.updated_at = now
        order.updated_at = now

        # Смена — пересчёт из заказов: completed даёт доход/счётчик, cancelled —
        # только расходы/пробег/время (отмена не начисляет доход и не считается заказом).
        db.flush()
        _recalc_order_shift(db, order, now)

        db.commit()
        db.refresh(order)

        logger.info(f"🔄 Статус заказа изменён: id={order.id}, {old_status} -> {new_status}")

        return _order_payload(order, _order_deliveries(db, order.id))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Ошибка изменения статуса заказа: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================
# ЭНДПОИНТЫ ДЛЯ СПРАВОЧНИКОВ
# ============================================================


@router.post("/directories/settings")
async def update_settings(
    data: Dict[str, Any], db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    """Обновление настроек"""
    try:
        now = datetime.now(timezone.utc)
        existing = (
            db.query(Settings).filter(Settings.is_active).order_by(Settings.id.desc()).first()
        )

        if existing:
            existing.fuel_consumption = data.get("fuelConsumption", 10.0)
            existing.fuel_price = data.get("fuelPrice", 50.0)
            existing.repair_cost = data.get("repairCost", 2.0)
            existing.additional_costs = data.get("additionalCosts", 0.0)
            existing.version = existing.version + 1
            existing.updated_at = now
            db.commit()
            db.refresh(existing)
            return {
                "status": "success",
                "settings": {
                    "id": existing.id,
                    "fuelConsumption": existing.fuel_consumption,
                    "fuelPrice": existing.fuel_price,
                    "repairCost": existing.repair_cost,
                    "additionalCosts": existing.additional_costs,
                    "version": existing.version,
                },
            }
        else:
            new_settings = Settings(
                fuel_consumption=data.get("fuelConsumption", 10.0),
                fuel_price=data.get("fuelPrice", 50.0),
                repair_cost=data.get("repairCost", 2.0),
                additional_costs=data.get("additionalCosts", 0.0),
                version=1,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
            db.add(new_settings)
            db.commit()
            db.refresh(new_settings)
            return {
                "status": "success",
                "settings": {
                    "id": new_settings.id,
                    "fuelConsumption": new_settings.fuel_consumption,
                    "fuelPrice": new_settings.fuel_price,
                    "repairCost": new_settings.repair_cost,
                    "additionalCosts": new_settings.additional_costs,
                    "version": new_settings.version,
                },
            }
    except Exception as e:
        logger.error(f"❌ Ошибка обновления настроек: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/directories/pricing")
async def update_pricing(
    data: Dict[str, Any], db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    """Обновление тарифов"""
    try:
        now = datetime.now(timezone.utc)
        existing = db.query(Pricing).filter(Pricing.is_active).order_by(Pricing.id.desc()).first()

        if existing:
            existing.receiving_fee = data.get("receivingFee", 50.0)
            existing.delivery_fee = data.get("deliveryFee", 100.0)
            existing.price_per_kg = data.get("pricePerKg", 5.0)
            existing.price_per_km = data.get("pricePerKm", 10.0)
            existing.base_coefficient = data.get("baseCoefficient", 1.0)
            existing.version = existing.version + 1
            existing.updated_at = now
            db.commit()
            db.refresh(existing)
            return {
                "status": "success",
                "pricing": {
                    "id": existing.id,
                    "receivingFee": existing.receiving_fee,
                    "deliveryFee": existing.delivery_fee,
                    "pricePerKg": existing.price_per_kg,
                    "pricePerKm": existing.price_per_km,
                    "baseCoefficient": existing.base_coefficient,
                    "version": existing.version,
                },
            }
        else:
            new_pricing = Pricing(
                receiving_fee=data.get("receivingFee", 50.0),
                delivery_fee=data.get("deliveryFee", 100.0),
                price_per_kg=data.get("pricePerKg", 5.0),
                price_per_km=data.get("pricePerKm", 10.0),
                base_coefficient=data.get("baseCoefficient", 1.0),
                version=1,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
            db.add(new_pricing)
            db.commit()
            db.refresh(new_pricing)
            return {
                "status": "success",
                "pricing": {
                    "id": new_pricing.id,
                    "receivingFee": new_pricing.receiving_fee,
                    "deliveryFee": new_pricing.delivery_fee,
                    "pricePerKg": new_pricing.price_per_kg,
                    "pricePerKm": new_pricing.price_per_km,
                    "baseCoefficient": new_pricing.base_coefficient,
                    "version": new_pricing.version,
                },
            }
    except Exception as e:
        logger.error(f"❌ Ошибка обновления тарифов: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/directories/x5")
async def update_x5_settings(
    data: Dict[str, Any], db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    """Обновление X5 настроек"""
    try:
        now = datetime.now(timezone.utc)
        existing = (
            db.query(X5Settings).filter(X5Settings.is_active).order_by(X5Settings.id.desc()).first()
        )

        if existing:
            existing.pickup_price = data.get("pickupPrice", 250.0)
            existing.delivery_price = data.get("deliveryPrice", 150.0)
            existing.per_km_price = data.get("perKmPrice", 25.0)
            existing.per_kg_price = data.get("perKgPrice", 10.0)
            existing.version = existing.version + 1
            existing.updated_at = now
            db.commit()
            db.refresh(existing)
            return {
                "status": "success",
                "x5Settings": {
                    "id": existing.id,
                    "pickupPrice": existing.pickup_price,
                    "deliveryPrice": existing.delivery_price,
                    "perKmPrice": existing.per_km_price,
                    "perKgPrice": existing.per_kg_price,
                    "version": existing.version,
                },
            }
        else:
            new_x5 = X5Settings(
                pickup_price=data.get("pickupPrice", 250.0),
                delivery_price=data.get("deliveryPrice", 150.0),
                per_km_price=data.get("perKmPrice", 25.0),
                per_kg_price=data.get("perKgPrice", 10.0),
                version=1,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
            db.add(new_x5)
            db.commit()
            db.refresh(new_x5)
            return {
                "status": "success",
                "x5Settings": {
                    "id": new_x5.id,
                    "pickupPrice": new_x5.pickup_price,
                    "deliveryPrice": new_x5.delivery_price,
                    "perKmPrice": new_x5.per_km_price,
                    "perKgPrice": new_x5.per_kg_price,
                    "version": new_x5.version,
                },
            }
    except Exception as e:
        logger.error(f"❌ Ошибка обновления X5 настроек: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/directories/magnit")
async def update_magnit_settings(
    data: Dict[str, Any], db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    """Обновление настроек магазина «Магнит»"""
    try:
        now = datetime.now(timezone.utc)
        existing = (
            db.query(MagnitSettings)
            .filter(MagnitSettings.is_active)
            .order_by(MagnitSettings.id.desc())
            .first()
        )

        if existing:
            existing.pickup_price = data.get("pickupPrice", 250.0)
            existing.delivery_price = data.get("deliveryPrice", 150.0)
            existing.per_km_price = data.get("perKmPrice", 25.0)
            existing.per_kg_price = data.get("perKgPrice", 10.0)
            existing.version = existing.version + 1
            existing.updated_at = now
            db.commit()
            db.refresh(existing)
            settings = existing
        else:
            settings = MagnitSettings(
                pickup_price=data.get("pickupPrice", 250.0),
                delivery_price=data.get("deliveryPrice", 150.0),
                per_km_price=data.get("perKmPrice", 25.0),
                per_kg_price=data.get("perKgPrice", 10.0),
                version=1,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
            db.add(settings)
            db.commit()
            db.refresh(settings)

        return {
            "status": "success",
            "magnitSettings": {
                "id": settings.id,
                "pickupPrice": settings.pickup_price,
                "deliveryPrice": settings.delivery_price,
                "perKmPrice": settings.per_km_price,
                "perKgPrice": settings.per_kg_price,
                "version": settings.version,
            },
        }
    except Exception as e:
        logger.error(f"❌ Ошибка обновления настроек Магнита: {e}")
        raise HTTPException(status_code=500, detail=str(e))
