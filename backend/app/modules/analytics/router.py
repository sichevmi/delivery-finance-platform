import calendar
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from app.core.database import get_db
from app.modules.deliveries.models import Delivery, Order, Shift
from app.modules.users.dependencies import get_current_user
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/analytics", tags=["analytics"])

MONTH_SHORT = ["Янв", "Фев", "Мар", "Апр", "Май", "Июн", "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек"]


def _iso_utc(dt: Optional[datetime]) -> Optional[str]:
    """ISO-строка UTC с offset (+00:00) для ответов API.

    В БД все naive-таймстампы — в UTC, поэтому naive трактуем как UTC.
    """
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat()


def _offset_delta(utc_offset_minutes: int) -> timedelta:
    """Смещение локального пояса устройства от UTC (минуты → timedelta)."""
    return timedelta(minutes=utc_offset_minutes)


def _local_day_range_utc(
    year: int, month: int, day: int, utc_offset_minutes: int
) -> tuple[datetime, datetime]:
    """Границы локального дня [start, end) в naive UTC.

    Локальная полночь дня (year, month, day) переводится в UTC вычитанием
    смещения устройства. Например, при +180 (MSK) 2026-01-10 00:00 локального
    времени = 2026-01-09 21:00 UTC.
    """
    offset = _offset_delta(utc_offset_minutes)
    start_local = datetime(year, month, day)
    end_local = start_local + timedelta(days=1)
    return start_local - offset, end_local - offset


def _order_duration_seconds(order: Order) -> int:
    """Длительность заказа: end_at - start_at (0, если таймстампы не заполнены)."""
    if order.start_at and order.end_at:
        return max(0, int((order.end_at - order.start_at).total_seconds()))
    return 0


def _month_bounds(year: int, month: int):
    start = datetime(year, month, 1)
    end = datetime(year + 1, 1, 1) if month == 12 else datetime(year, month + 1, 1)
    return start, end


def _day_bounds(year: int, month: int, day: int):
    start = datetime(year, month, day)
    days_in_month = calendar.monthrange(year, month)[1]
    if day < days_in_month:
        end = datetime(year, month, day + 1)
    else:
        end = datetime(year + 1, 1, 1) if month == 12 else datetime(year, month + 1, 1)
    return start, end


def _summary_from_shifts(shifts) -> dict:
    """Сводка по сменам: только total_income и оба пробега."""
    total_income = sum((s.total_income or 0.0) for s in shifts)
    total_order_distance = sum((s.total_distance or 0.0) for s in shifts)
    total_idle = sum((s.total_idle_distance or 0.0) for s in shifts)
    total_distance = total_order_distance + total_idle
    total_orders = sum((s.orders_count or 0) for s in shifts)
    total_time = sum((s.duration_seconds or 0) for s in shifts)

    return {
        "totalIncome": round(total_income, 2),
        "totalDistance": round(total_distance, 2),
        "totalOrders": total_orders,
        "totalTimeSeconds": total_time,
    }


@router.get("")
async def get_analytics(
    year: int = Query(...),
    month: Optional[int] = Query(None),
    day: Optional[int] = Query(None),
    period: str = Query("year"),
    utcOffsetMinutes: int = Query(0, ge=-720, le=840),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    try:
        if period == "year":
            return _year_data(db, current_user.id, year, utcOffsetMinutes)
        if period == "month":
            if month is None:
                raise HTTPException(400, "month is required")
            return _month_data(db, current_user.id, year, month, utcOffsetMinutes)
        if period == "day":
            if month is None or day is None:
                raise HTTPException(400, "month and day are required")
            return _day_data(db, current_user.id, year, month, day, utcOffsetMinutes)
        raise HTTPException(400, f"Unknown period: {period}")
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Analytics error")
        raise HTTPException(500, str(e))


# ============================================================
# YEAR
# ============================================================


def _year_data(db: Session, user_id: int, year: int, utc_offset_minutes: int = 0) -> dict:
    offset = _offset_delta(utc_offset_minutes)
    start = datetime(year, 1, 1) - offset
    end = datetime(year + 1, 1, 1) - offset

    shifts = (
        db.query(Shift)
        .filter(
            Shift.user_id == user_id,
            Shift.created_at >= start,
            Shift.created_at < end,
        )
        .all()
    )

    # Итоговая сводка по всем сменам за год
    summary = _summary_from_shifts(shifts)

    # График и плашки — по месяцам
    month_buckets = {m: {"income": 0.0, "orders": 0} for m in range(1, 13)}
    for s in shifts:
        if not s.created_at:
            continue
        m = (s.created_at + offset).month
        month_buckets[m]["income"] += s.total_income or 0.0
        month_buckets[m]["orders"] += s.orders_count or 0

    chart_points = []
    period_tiles = []
    for m in range(1, 13):
        b = month_buckets[m]
        chart_points.append(
            {
                "label": MONTH_SHORT[m - 1],
                "value": round(b["income"], 2),
                "ordersCount": b["orders"],
            }
        )
        period_tiles.append(
            {
                "title": MONTH_SHORT[m - 1],
                "profit": round(b["income"], 2),
                "ordersCount": b["orders"],
                "startDate": datetime(year, m, 1).isoformat(),
                "endDate": (
                    datetime(year + 1, 1, 1) if m == 12 else datetime(year, m + 1, 1)
                ).isoformat(),
            }
        )

    return {
        "summary": summary,
        "chartPoints": chart_points,
        "periodTiles": period_tiles,
    }


# ============================================================
# MONTH
# ============================================================


def _month_data(
    db: Session, user_id: int, year: int, month: int, utc_offset_minutes: int = 0
) -> dict:
    offset = _offset_delta(utc_offset_minutes)
    start, end = _month_bounds(year, month)
    start = start - offset
    end = end - offset

    shifts = (
        db.query(Shift)
        .filter(
            Shift.user_id == user_id,
            Shift.created_at >= start,
            Shift.created_at < end,
        )
        .all()
    )

    summary = _summary_from_shifts(shifts)

    days_in_month = calendar.monthrange(year, month)[1]
    day_buckets = {d: {"income": 0.0, "orders": 0} for d in range(1, days_in_month + 1)}
    for s in shifts:
        if not s.created_at:
            continue
        d = (s.created_at + offset).day
        if d in day_buckets:
            day_buckets[d]["income"] += s.total_income or 0.0
            day_buckets[d]["orders"] += s.orders_count or 0

    chart_points = []
    period_tiles = []
    for d in range(1, days_in_month + 1):
        b = day_buckets[d]
        chart_points.append(
            {
                "label": str(d),
                "value": round(b["income"], 2),
                "ordersCount": b["orders"],
            }
        )
        period_tiles.append(
            {
                "title": f"{d} {MONTH_SHORT[month - 1]}",
                "profit": round(b["income"], 2),
                "ordersCount": b["orders"],
                "startDate": datetime(year, month, d).isoformat(),
                "endDate": (datetime(year, month, d + 1) if d < days_in_month else end).isoformat(),
            }
        )

    return {
        "summary": summary,
        "chartPoints": chart_points,
        "periodTiles": period_tiles,
    }


# ============================================================
# DAY
# ============================================================


def _day_data(
    db: Session,
    user_id: int,
    year: int,
    month: int,
    day: int,
    utc_offset_minutes: int = 0,
) -> dict:
    start, end = _local_day_range_utc(year, month, day, utc_offset_minutes)

    # Сводка за день — по сменам
    shifts = (
        db.query(Shift)
        .filter(
            Shift.user_id == user_id,
            Shift.created_at >= start,
            Shift.created_at < end,
        )
        .all()
    )
    summary = _summary_from_shifts(shifts)

    # Плашки — только завершённые заказы за день (in_progress/paused/cancelled
    # не показываем: отмены доступны в GET /orders?status=cancelled)
    orders = (
        db.query(Order)
        .filter(
            Order.user_id == user_id,
            Order.start_at >= start,
            Order.start_at < end,
            Order.status == "completed",
        )
        .order_by(Order.start_at.desc())
        .all()
    )

    period_tiles = []
    for o in orders:
        # Кол-во доставок
        deliveries_count = db.query(Delivery).filter(Delivery.order_id == o.id).count()

        period_tiles.append(
            {
                "orderId": o.id,
                "serviceName": o.service_name or "Заказ",
                "profit": round(o.total_income or 0.0, 2),
                "deliveriesCount": deliveries_count,
                "startDate": _iso_utc(o.start_at),
                "endDate": _iso_utc(o.end_at),
            }
        )

    return {
        "summary": summary,
        "chartPoints": [],  # за день график не показываем
        "periodTiles": period_tiles,
    }


# ============================================================
# ORDER DETAILS
# ============================================================


@router.get("/order/{order_id}")
async def get_order_details(
    order_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Полная информация о заказе для страницы деталей."""
    order = db.query(Order).filter(Order.id == order_id, Order.user_id == current_user.id).first()
    if not order:
        raise HTTPException(404, "Заказ не найден")

    deliveries = db.query(Delivery).filter(Delivery.order_id == order.id).all()

    return {
        "id": order.id,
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
        "deliveries": [
            {
                "id": d.id,
                "number": d.number,
                "weight": d.weight,
                "distanceToShop": d.distance_to_shop,
                "distanceToClient": d.distance_to_client,
                "paidDistanceNoBypass": d.paid_distance_no_bypass,
                "tip": d.tip,
                "status": d.status,
                "startAt": _iso_utc(d.start_at),
                "endAt": _iso_utc(d.end_at),
            }
            for d in deliveries
        ],
    }
