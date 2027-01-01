"""«Сплит» — кредитная карта с лимитом и графиком платежей (как Яндекс Сплит).

Чистая логика (без БД): дефолтная дата первого платежа, генерация графика
равных платежей, пересчёт после досрочного погашения. Сервисный слой
(покупка, оплата, досрочное погашение, «Ближайшие платежи») — ниже в этом
же модуле.

Правила графика:

* ``monthly`` — платежи 1-го числа каждого месяца, количество = ``term_months``;
* ``biweekly`` (только срок 2 месяца) — платежи 1-го и 16-го числа,
  количество = ``term_months * 2``;
* платежи равные, сумма графика = сумма покупки (переплата 0), «хвост» копеек
  уходит в последний платёж;
* дефолт даты первого платежа — ближайшая платёжная дата строго после даты
  покупки (для ``biweekly`` покупка 1-го числа → 16-е того же месяца).
"""

import calendar
from datetime import date, datetime, time
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from typing import Optional, Sequence
from uuid import uuid4

from app.modules.accounting import schemas, services
from app.modules.accounting.models import (
    Account,
    SplitPayment,
    SplitPurchase,
    Transaction,
)
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

PENNY = Decimal("0.01")
ZERO = Decimal("0.00")

TERM_MONTHS = (2, 4, 6, 12, 24)
MONTHLY = "monthly"
BIWEEKLY = "biweekly"
FREQUENCIES = (MONTHLY, BIWEEKLY)
BIWEEKLY_TERM = 2  # biweekly доступен только для срока 2 месяца
PAYMENT_DAYS = (1, 16)

# Происхождение операций, созданных сплитом (защищены от правки/удаления).
PURCHASE_SOURCE = "split_purchase"
PAYMENT_SOURCE = "split_payment"


# ============================================================
# ДАТЫ
# ============================================================


def _add_months(day: date, months: int) -> date:
    """Дата через ``months`` месяцев с сохранением числа (clamp по длине месяца)."""
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


def next_payment_date(day: date, frequency: str) -> date:
    """Ближайшая платёжная дата строго после ``day``.

    * ``monthly`` → 1-е число следующего месяца;
    * ``biweekly`` → ближайшее из {1, 16} строго после ``day``
      (1-е число → 16-е того же месяца, 16-е → 1-е следующего).
    """
    if frequency == BIWEEKLY:
        if day.day < 16:
            return day.replace(day=16)
        return _add_months(day.replace(day=1), 1)
    return _add_months(day.replace(day=1), 1)


def default_first_payment_date(purchase_date: date, frequency: str) -> date:
    """Дата первого платежа по умолчанию — ближайшая платёжная дата после покупки."""
    return next_payment_date(purchase_date, frequency)


def payments_count(term_months: int, frequency: str) -> int:
    """Количество платежей в графике."""
    if frequency == BIWEEKLY:
        return term_months * 2
    return term_months


def payment_dates(first_payment_date: date, term_months: int, frequency: str) -> list[date]:
    """Даты платежей графика: первая — ``first_payment_date``, далее по частоте.

    Месячные даты считаются от ПЕРВОЙ даты (``first + i месяцев``), чтобы
    число не «сползало» после короткого месяца (31 янв → 28 фев → 31 мар).
    """
    count = payments_count(term_months, frequency)
    if frequency != BIWEEKLY:
        return [_add_months(first_payment_date, i) for i in range(count)]
    dates = [first_payment_date]
    while len(dates) < count:
        dates.append(next_payment_date(dates[-1], BIWEEKLY))
    return dates


# ============================================================
# СУММЫ
# ============================================================


def split_amount(total: Decimal, count: int) -> list[Decimal]:
    """Делит сумму на ``count`` равных платежей; хвост копеек — в последний платёж."""
    total = Decimal(total).quantize(PENNY, rounding=ROUND_HALF_UP)
    if count <= 0:
        return []
    base = (total / count).quantize(PENNY, rounding=ROUND_HALF_UP)
    last = total - base * (count - 1)
    if last <= ZERO:
        # Округление вверх «съело» последний платёж — округляем вниз.
        base = (total / count).quantize(PENNY, rounding=ROUND_DOWN)
        last = total - base * (count - 1)
    return [base] * (count - 1) + [last]


def build_schedule(
    amount: Decimal, term_months: int, frequency: str, first_payment_date: date
) -> list[dict]:
    """График платежей: ``[{"due_date": date, "amount": Decimal}, ...]``."""
    dates = payment_dates(first_payment_date, term_months, frequency)
    amounts = split_amount(amount, len(dates))
    return [{"due_date": d, "amount": a} for d, a in zip(dates, amounts)]


def redistribute(new_total: Decimal, count: int) -> list[Decimal]:
    """Пересчёт будущих платежей под новый остаток (даты сохраняются)."""
    return split_amount(new_total, count)


# ============================================================
# ФАКТИЧЕСКАЯ СУММА ПЛАТЕЖА (ОТКЛОНЕНИЕ ОТ ГРАФИКА)
# ============================================================


def allocate_paid_amounts(planned: Sequence[Decimal], actual: Decimal) -> list[Decimal]:
    """Раскладывает фактическую сумму платежа по выбранным строкам графика.

    Первые строки получают плановые суммы, последняя — остаток (переплата
    уходит в неё целиком). При недоплате уменьшение идёт с последней строки
    назад, но не ниже копейки (``amount = 0`` у оплаченной строки не нужен).
    Суммы не хватило на все строки → ``ValueError``.
    """
    result = [_money(value) for value in planned]
    if not result:
        return result
    rest = _money(_money(actual) - sum(result, ZERO))
    if rest >= ZERO:
        result[-1] = _money(result[-1] + rest)
        return result
    cut = _money(-rest)
    for index in range(len(result) - 1, -1, -1):
        if cut <= ZERO:
            break
        room = _money(result[index] - PENNY)
        if room <= ZERO:
            continue
        take = cut if cut < room else room
        result[index] = _money(result[index] - take)
        cut = _money(cut - take)
    if cut > ZERO:
        raise ValueError("Сумма платежа слишком мала для выбранных платежей")
    return result


def apply_amount_delta(pending_amounts: Sequence[Decimal], deviation: Decimal) -> list[Decimal]:
    """Сдвиг сумм неоплаченных строк графика на отклонение факта от плана.

    ``deviation > 0`` (переплата) — уменьшаем суммы с последней строки
    каскадом; обнулившиеся строки возвращаются как ``0`` (сервис их удаляет).
    ``deviation < 0`` (недоплата) — увеличиваем последнюю строку. Переплата
    больше остатка → ``ValueError``; недоплата без pending-строк →
    ``ValueError``. Даты и количество оставшихся строк не меняются.
    """
    result = [_money(value) for value in pending_amounts]
    delta = _money(deviation)
    if delta == ZERO:
        return result
    if delta < ZERO:
        if not result:
            raise ValueError("Недоплата по последнему платежу графика невозможна")
        result[-1] = _money(result[-1] - delta)
        return result
    rest = delta
    for index in range(len(result) - 1, -1, -1):
        if rest <= ZERO:
            break
        amount = result[index]
        cut = rest if rest < amount else amount
        result[index] = _money(amount - cut)
        rest = _money(rest - cut)
    if rest > ZERO:
        left = sum((_money(value) for value in pending_amounts), ZERO)
        raise ValueError(f"Сумма больше остатка по покупке: осталось {_money(left)}")
    return result


def validate_params(term_months: int, frequency: str) -> None:
    """Проверяет допустимость срока и частоты (``ValueError`` при ошибке)."""
    if term_months not in TERM_MONTHS:
        allowed = ", ".join(str(m) for m in TERM_MONTHS)
        raise ValueError(f"Срок сплита должен быть одним из: {allowed}")
    if frequency not in FREQUENCIES:
        raise ValueError("Частота платежей: monthly или biweekly")
    if frequency == BIWEEKLY and term_months != BIWEEKLY_TERM:
        raise ValueError("Раз в две недели (biweekly) доступно только для срока 2 месяца")


def preview(
    amount: Decimal,
    term_months: int,
    frequency: str,
    purchase_date: Optional[date] = None,
    first_payment_date: Optional[date] = None,
) -> dict:
    """Предпросмотр графика: дата первого платежа, платёж, переплата, график."""
    validate_params(term_months, frequency)
    if first_payment_date is None:
        if purchase_date is None:
            raise ValueError("Нужна дата покупки или дата первого платежа")
        first_payment_date = default_first_payment_date(purchase_date, frequency)
    schedule = build_schedule(amount, term_months, frequency, first_payment_date)
    schedule_total = ZERO
    for item in schedule:
        schedule_total += item["amount"]
    normalized = Decimal(amount).quantize(PENNY, rounding=ROUND_HALF_UP)
    return {
        "first_payment_date": first_payment_date,
        "payments_count": len(schedule),
        "payment_amount": schedule[0]["amount"] if schedule else ZERO,
        "last_payment_amount": schedule[-1]["amount"] if schedule else ZERO,
        "total": schedule_total,
        "overpay": schedule_total - normalized,
        "schedule": schedule,
    }


# ============================================================
# СЕРВИСНЫЙ СЛОЙ: ПОКУПКИ, ПЛАТЕЖИ, ДОСРОЧНОЕ ПОГАШЕНИЕ
# ============================================================


def _start_of_day(day: date) -> datetime:
    """Дата → naive UTC-таймстамп 00:00 (все операции проекта — naive UTC)."""
    return datetime.combine(day, time.min)


def _get_purchase_or_404(db: Session, user_id: int, purchase_id: int) -> SplitPurchase:
    purchase = (
        db.query(SplitPurchase)
        .filter(SplitPurchase.id == purchase_id, SplitPurchase.user_id == user_id)
        .first()
    )
    if purchase is None:
        raise HTTPException(status_code=404, detail="Покупка в сплит не найдена")
    return purchase


def _get_split_account(
    db: Session, user_id: int, account_id: int, allow_archived: bool = False
) -> Account:
    account = services._get_account_or_404(db, user_id, account_id)
    if account.type != "split":
        raise HTTPException(status_code=400, detail="Операция доступна только для счёта «Сплит»")
    if account.is_archived and not allow_archived:
        raise HTTPException(status_code=400, detail="Счёт в архиве — выберите другой счёт")
    return account


def _resolve_payment_source(
    db: Session, user_id: int, split_account: Account, from_account_id: Optional[int]
) -> Account:
    """Счёт-источник платежа: явный ``fromAccountId`` или ``payment_account_id`` сплита."""
    source_id = from_account_id if from_account_id is not None else split_account.payment_account_id
    if source_id is None:
        raise HTTPException(
            status_code=400,
            detail="Укажите счёт-источник платежа: у сплит-счёта он не задан по умолчанию",
        )
    services._validate_payment_account(db, user_id, source_id, self_id=split_account.id)
    return services._get_account_or_404(db, user_id, source_id)


def _payment_out(payment: SplitPayment, today: date) -> schemas.SplitPaymentOut:
    """Строка графика с эффективным статусом (``overdue`` не хранится в БД)."""
    if payment.status == "paid":
        status = "paid"
    elif payment.due_date < today:
        status = "overdue"
    else:
        status = "pending"
    paid_kind = None
    if payment.status == "paid" and payment.paid_date is not None:
        paid_kind = "early" if payment.paid_date < payment.due_date else "scheduled"
    return schemas.SplitPaymentOut(
        id=payment.id,
        purchase_id=payment.purchase_id,
        account_id=payment.account_id,
        due_date=payment.due_date,
        amount=services._quantize(services._to_decimal(payment.amount)),
        paid=bool(payment.paid),
        paid_date=payment.paid_date,
        status=status,
        paid_kind=paid_kind,
        transaction_id=payment.transaction_id,
    )


def _purchase_out(
    purchase: SplitPurchase, payments: list[SplitPayment], today: date
) -> schemas.SplitPurchaseOut:
    """Покупка с графиком, оплаченной суммой и прогрессом (0..100%)."""
    total = ZERO
    paid_total = ZERO
    paid_count = 0
    for payment in payments:
        amount = services._quantize(services._to_decimal(payment.amount))
        total += amount
        if payment.status == "paid":
            paid_total += amount
            paid_count += 1
    progress = float((paid_total / total * 100).quantize(PENNY)) if total > 0 else 0.0
    return schemas.SplitPurchaseOut(
        id=purchase.id,
        account_id=purchase.account_id,
        amount=services._quantize(services._to_decimal(purchase.amount)),
        purchase_date=purchase.purchase_date,
        term_months=purchase.term_months,
        frequency=purchase.frequency,
        first_payment_date=purchase.first_payment_date,
        payment_amount=services._quantize(services._to_decimal(purchase.payment_amount)),
        status=purchase.status,
        transaction_id=purchase.transaction_id,
        paid_amount=paid_total,
        remaining_amount=total - paid_total,
        payments_paid=paid_count,
        payments_total=len(payments),
        progress=progress,
        payments=[_payment_out(p, today) for p in payments],
    )


def _payments_by_purchase(db: Session, purchase_ids: list[int]) -> dict[int, list[SplitPayment]]:
    if not purchase_ids:
        return {}
    rows = (
        db.query(SplitPayment)
        .filter(SplitPayment.purchase_id.in_(purchase_ids))
        .order_by(SplitPayment.due_date.asc(), SplitPayment.id.asc())
        .all()
    )
    grouped: dict[int, list[SplitPayment]] = {}
    for row in rows:
        grouped.setdefault(row.purchase_id, []).append(row)
    return grouped


def _today() -> date:
    """Текущая дата (naive UTC — как и все таймстампы проекта)."""
    return datetime.utcnow().date()


def _money(value) -> Decimal:
    """Decimal с округлением до копеек (единая точка для сумм сплита)."""
    return services._quantize(services._to_decimal(value))


# ============================================================
# ПРЕДПРОСМОТР
# ============================================================


def preview_schedule(
    amount: Decimal,
    term_months: int,
    frequency: str,
    purchase_date: Optional[date] = None,
    first_payment_date: Optional[date] = None,
) -> schemas.SplitPreviewOut:
    """Предпросмотр графика для формы покупки (``ValueError`` → HTTP 400)."""
    try:
        result = preview(amount, term_months, frequency, purchase_date, first_payment_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return schemas.SplitPreviewOut(
        first_payment_date=result["first_payment_date"],
        payments_count=result["payments_count"],
        payment_amount=result["payment_amount"],
        last_payment_amount=result["last_payment_amount"],
        total=result["total"],
        overpay=result["overpay"],
        schedule=[
            schemas.SplitScheduleItem(due_date=item["due_date"], amount=item["amount"])
            for item in result["schedule"]
        ],
    )


# ============================================================
# ПОКУПКА В СПЛИТ
# ============================================================


def _split_debt(db: Session, user_id: int, account_id: int) -> Decimal:
    """Текущий долг по сплит-счёту (сумма pending-платежей активных покупок)."""
    stats = services._split_accounts_stats(db, user_id).get(account_id, {})
    return _money(stats.get("debt", ZERO))


def _available(account: Account, debt: Decimal) -> Decimal:
    limit = services._to_decimal_opt(account.credit_limit)
    if limit is None:
        raise HTTPException(status_code=400, detail="У сплит-счёта не задан кредитный лимит")
    return limit - debt


def create_purchase(
    db: Session, user_id: int, data: schemas.SplitPurchaseCreate
) -> schemas.SplitPurchaseOut:
    """Покупка в сплит: expense на сплит-счёте + график платежей."""
    try:
        validate_params(data.term_months, data.frequency)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    account = _get_split_account(db, user_id, data.account_id)
    services.ensure_defaults(db, user_id)
    category = services._get_category_or_404(db, user_id, data.category_id)
    if category.kind != "expense":
        raise HTTPException(
            status_code=400, detail="Категория покупки в сплит должна быть расходной"
        )
    if category.is_archived:
        raise HTTPException(status_code=400, detail="Категория в архиве — выберите другую")

    amount = _money(data.amount)
    debt = _split_debt(db, user_id, account.id)
    available = _available(account, debt)
    if amount > available:
        raise HTTPException(
            status_code=400,
            detail=f"Сумма превышает доступный лимит: доступно {_money(available)}",
        )

    first_date = data.first_payment_date or default_first_payment_date(
        data.purchase_date, data.frequency
    )
    if first_date <= data.purchase_date:
        raise HTTPException(
            status_code=400, detail="Дата первого платежа должна быть позже даты покупки"
        )
    schedule = build_schedule(amount, data.term_months, data.frequency, first_date)

    purchase_tx = Transaction(
        user_id=user_id,
        account_id=account.id,
        category_id=category.id,
        kind="expense",
        amount=amount,
        occurred_at=_start_of_day(data.purchase_date),
        comment=data.comment,
        source=PURCHASE_SOURCE,
        is_system=True,
    )
    db.add(purchase_tx)
    db.flush()

    purchase = SplitPurchase(
        user_id=user_id,
        account_id=account.id,
        amount=amount,
        purchase_date=data.purchase_date,
        term_months=data.term_months,
        frequency=data.frequency,
        first_payment_date=first_date,
        payment_amount=schedule[0]["amount"],
        status="active",
        transaction_id=purchase_tx.id,
    )
    db.add(purchase)
    db.flush()
    for item in schedule:
        db.add(
            SplitPayment(
                purchase_id=purchase.id,
                account_id=account.id,
                due_date=item["due_date"],
                amount=item["amount"],
                paid=False,
                paid_date=None,
                status="pending",
                transaction_id=None,
            )
        )
    db.commit()
    db.refresh(purchase)
    payments = _payments_by_purchase(db, [purchase.id]).get(purchase.id, [])
    return _purchase_out(purchase, payments, _today())


def list_purchases(
    db: Session, user_id: int, account_id: Optional[int] = None, status: Optional[str] = None
) -> list[schemas.SplitPurchaseOut]:
    """Покупки пользователя (опционально: по счёту и статусу ``active``/``closed``)."""
    query = db.query(SplitPurchase).filter(SplitPurchase.user_id == user_id)
    if account_id is not None:
        query = query.filter(SplitPurchase.account_id == account_id)
    if status is not None:
        query = query.filter(SplitPurchase.status == status)
    purchases = query.order_by(SplitPurchase.purchase_date.desc(), SplitPurchase.id.desc()).all()
    grouped = _payments_by_purchase(db, [p.id for p in purchases])
    today = _today()
    return [_purchase_out(p, grouped.get(p.id, []), today) for p in purchases]


def delete_purchase(db: Session, user_id: int, purchase_id: int) -> None:
    """Удаляет покупку без оплат: график и expense-операцию покупки."""
    purchase = _get_purchase_or_404(db, user_id, purchase_id)
    paid = (
        db.query(SplitPayment.id)
        .filter(SplitPayment.purchase_id == purchase.id, SplitPayment.status == "paid")
        .first()
    )
    if paid is not None:
        raise HTTPException(
            status_code=400, detail="Нельзя удалить покупку с оплаченными платежами"
        )
    transaction = None
    if purchase.transaction_id is not None:
        transaction = (
            db.query(Transaction)
            .filter(Transaction.id == purchase.transaction_id, Transaction.user_id == user_id)
            .first()
        )
    db.query(SplitPayment).filter(SplitPayment.purchase_id == purchase.id).delete(
        synchronize_session=False
    )
    db.delete(purchase)
    if transaction is not None:
        db.delete(transaction)
    db.commit()


# ============================================================
# «БЛИЖАЙШИЕ ПЛАТЕЖИ» (агрегат по датам)
# ============================================================


def upcoming(
    db: Session, user_id: int, account_id: Optional[int] = None, limit: int = 10
) -> schemas.SplitUpcomingOut:
    """Будущие платежи, агрегированные по дате: «1 янв — 7 744 ₽».

    Берутся только ``status='pending'`` платежи активных покупок; строки
    с ``due_date < today`` помечаются ``is_overdue=True`` (не скрываются —
    это напоминание о просрочке).
    """
    query = (
        db.query(
            SplitPayment.due_date,
            func.coalesce(func.sum(SplitPayment.amount), 0),
            func.count(SplitPayment.id),
        )
        .join(SplitPurchase, SplitPayment.purchase_id == SplitPurchase.id)
        .filter(
            SplitPurchase.user_id == user_id,
            SplitPurchase.status == "active",
            SplitPayment.status == "pending",
        )
    )
    if account_id is not None:
        query = query.filter(SplitPayment.account_id == account_id)
    rows = (
        query.group_by(SplitPayment.due_date)
        .order_by(SplitPayment.due_date.asc())
        .limit(limit)
        .all()
    )
    today = _today()
    items = []
    total = ZERO
    for due_date, amount_sum, cnt in rows:
        amount = _money(amount_sum)
        total = total + amount
        items.append(
            schemas.SplitUpcomingItem(
                date=due_date, amount=amount, count=int(cnt), is_overdue=due_date < today
            )
        )
    return schemas.SplitUpcomingOut(items=items, total=_money(total))


# ============================================================
# ОПЛАТА ПЛАТЕЖЕЙ И ДОСРОЧНОЕ ПОГАШЕНИЕ
# ============================================================


def _create_payment_transfer(
    db: Session,
    user_id: int,
    source_account: Account,
    split_account: Account,
    amount: Decimal,
    occurred_on: date,
    comment: Optional[str],
) -> Transaction:
    """Перевод «счёт-источник → сплит-счёт» (списание долга, ``source='split_payment'``)."""
    transaction = Transaction(
        user_id=user_id,
        account_id=source_account.id,
        to_account_id=split_account.id,
        category_id=None,
        kind="transfer",
        amount=amount,
        occurred_at=_start_of_day(occurred_on),
        comment=comment,
        source=PAYMENT_SOURCE,
        is_system=True,
        transfer_group_id=str(uuid4()),
    )
    db.add(transaction)
    db.flush()
    return transaction


def _refresh_purchase_after_payments(db: Session, purchase: SplitPurchase) -> None:
    """Флашит изменения платежей, закрывает покупку без pending и обновляет ``payment_amount``."""
    db.flush()
    pending = (
        db.query(SplitPayment)
        .filter(SplitPayment.purchase_id == purchase.id, SplitPayment.status == "pending")
        .order_by(SplitPayment.due_date.asc(), SplitPayment.id.asc())
        .all()
    )
    if not pending:
        purchase.status = "closed"
    else:
        purchase.payment_amount = _money(pending[0].amount)


def _mark_paid(payments: list[SplitPayment], paid_date: date, transaction_id: int) -> None:
    for payment in payments:
        payment.paid = True
        payment.paid_date = paid_date
        payment.status = "paid"
        payment.transaction_id = transaction_id


def _plan_credit_next(pending: list[SplitPayment], amount: Decimal) -> list[SplitPayment]:
    """Какие ближайшие платежи закрыть на ``amount`` (сумма должна совпасть точно)."""
    cumulative = ZERO
    chosen: list[SplitPayment] = []
    for payment in pending:
        value = _money(payment.amount)
        if cumulative + value > amount:
            break
        cumulative = cumulative + value
        chosen.append(payment)
        if cumulative == amount:
            return chosen
    running = ZERO
    options = []
    for payment in pending[:3]:
        running = running + _money(payment.amount)
        options.append(str(running))
    hint = ", ".join(options) if options else "нет платежей"
    raise HTTPException(
        status_code=400,
        detail=(
            "Сумма должна точно совпадать с суммой ближайших платежей "
            f"(например: {hint}), либо выберите пересчёт графика"
        ),
    )


def _shift_pending_amounts(
    db: Session, purchase: SplitPurchase, paid_ids: Sequence[int], deviation: Decimal
) -> None:
    """Сдвигает суммы неоплаченных строк покупки на отклонение факта от плана.

    Переплата уменьшает суммы с конца графика (обнулившиеся строки удаляются),
    недоплата увеличивает последнюю pending-строку. Даты графика не меняются.
    """
    deviation = _money(deviation)
    if deviation == ZERO:
        return
    paid = set(paid_ids)
    pending = [payment for payment in _pending_payments(db, purchase.id) if payment.id not in paid]
    try:
        adjusted = apply_amount_delta([_money(payment.amount) for payment in pending], deviation)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    for payment, new_amount in zip(pending, adjusted):
        if new_amount <= ZERO:
            db.delete(payment)
            continue
        payment.amount = new_amount
    db.flush()


def pay_payments(db: Session, user_id: int, data: schemas.SplitPayIn) -> schemas.SplitPayOut:
    """Оплата строк графика (плановый или досрочный платёж по строке).

    Создаёт один transfer-перевод со счёта-источника на сплит-счёт на сумму
    платежей; строки становятся ``paid`` (``paid_date`` = дата оплаты, даты
    графика не меняются → при ``paid_date < due_date`` это ``paidKind='early'``).

    ``amount`` — фактическая сумма платежа (``None`` — сумма выбранных строк).
    Отклонение факта от плана уходит в хвост графика: переплата уменьшает
    суммы неоплаченных строк с конца, недоплата — увеличивает последнюю из
    них. Даты графика не меняются, оплаченная строка хранит факт.
    """
    payment_ids = list(dict.fromkeys(data.payment_ids))
    rows = (
        db.query(SplitPayment)
        .join(SplitPurchase, SplitPayment.purchase_id == SplitPurchase.id)
        .filter(SplitPayment.id.in_(payment_ids), SplitPurchase.user_id == user_id)
        .order_by(SplitPayment.due_date.asc(), SplitPayment.id.asc())
        .all()
    )
    if len(rows) != len(payment_ids):
        raise HTTPException(status_code=404, detail="Платёж не найден")
    if len({row.purchase_id for row in rows}) > 1:
        raise HTTPException(
            status_code=400, detail="Платежи должны относиться к одной покупке в сплит"
        )
    purchase = db.query(SplitPurchase).filter(SplitPurchase.id == rows[0].purchase_id).one()
    if purchase.status == "closed":
        raise HTTPException(status_code=400, detail="Покупка уже закрыта")
    if any(row.status == "paid" for row in rows):
        raise HTTPException(status_code=400, detail="Платёж уже оплачен")

    split_account = _get_split_account(db, user_id, purchase.account_id, allow_archived=True)
    source = _resolve_payment_source(db, user_id, split_account, data.from_account_id)
    paid_date = data.paid_date or _today()

    total = ZERO
    for row in rows:
        total = total + _money(row.amount)
    total = _money(total)
    actual = total if data.amount is None else _money(data.amount)
    if actual <= ZERO:
        raise HTTPException(status_code=400, detail="Сумма платежа должна быть больше нуля")
    deviation = _money(actual - total)
    try:
        paid_amounts = allocate_paid_amounts([_money(row.amount) for row in rows], actual)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    # Отклонение факта от плана сдвигает хвост графика (до создания перевода)
    _shift_pending_amounts(db, purchase, payment_ids, deviation)

    transfer = _create_payment_transfer(
        db,
        user_id,
        source,
        split_account,
        actual,
        paid_date,
        data.comment or f"Платёж по сплиту #{purchase.id}",
    )
    for row, paid_amount in zip(rows, paid_amounts):
        row.amount = paid_amount
    _mark_paid(rows, paid_date, transfer.id)
    _refresh_purchase_after_payments(db, purchase)
    db.commit()
    db.refresh(purchase)

    payments = _payments_by_purchase(db, [purchase.id]).get(purchase.id, [])
    return schemas.SplitPayOut(
        transaction_id=transfer.id,
        amount=actual,
        deviation=deviation,
        purchase=_purchase_out(purchase, payments, _today()),
    )


def _pending_payments(db: Session, purchase_id: int) -> list[SplitPayment]:
    """Неоплаченные строки графика покупки в порядке дат."""
    return (
        db.query(SplitPayment)
        .filter(SplitPayment.purchase_id == purchase_id, SplitPayment.status == "pending")
        .order_by(SplitPayment.due_date.asc(), SplitPayment.id.asc())
        .all()
    )


def prepay_purchase(
    db: Session, user_id: int, purchase_id: int, data: schemas.SplitPrepayIn
) -> schemas.SplitPayOut:
    """Досрочное погашение покупки одним переводом на сплит-счёт.

    * ``amount == остаток`` — закрываются все pending-строки, покупка ``closed``;
    * ``strategy='recalc'`` — остаток уменьшается на ``amount`` и делится заново
      между будущими pending-строками равными долями (даты сохраняются, «хвост»
      копеек — в последний платёж); строки не закрываются;
    * ``strategy='credit_next'`` — закрываются ближайшие pending-строки, сумма
      должна точно совпадать с их суммой.
    """
    purchase = _get_purchase_or_404(db, user_id, purchase_id)
    if purchase.status == "closed":
        raise HTTPException(status_code=400, detail="Покупка уже закрыта")
    pending = _pending_payments(db, purchase.id)
    if not pending:
        raise HTTPException(status_code=400, detail="По покупке нет неоплаченных платежей")

    remaining = ZERO
    for payment in pending:
        remaining = remaining + _money(payment.amount)
    remaining = _money(remaining)

    amount = _money(data.amount)
    if amount > remaining:
        raise HTTPException(
            status_code=400, detail=f"Сумма больше остатка по покупке: осталось {remaining}"
        )

    split_account = _get_split_account(db, user_id, purchase.account_id, allow_archived=True)
    source = _resolve_payment_source(db, user_id, split_account, data.from_account_id)
    paid_date = data.paid_date or _today()
    comment = data.comment or f"Досрочное погашение сплита #{purchase.id}"

    if amount == remaining:
        # Полное погашение — закрываем все оставшиеся строки.
        transfer = _create_payment_transfer(
            db, user_id, source, split_account, amount, paid_date, comment
        )
        _mark_paid(pending, paid_date, transfer.id)
    elif data.strategy == "credit_next":
        chosen = _plan_credit_next(pending, amount)
        transfer = _create_payment_transfer(
            db, user_id, source, split_account, amount, paid_date, comment
        )
        _mark_paid(chosen, paid_date, transfer.id)
    else:
        # Пересчёт графика: строки не закрываются, меняются только суммы.
        new_total = _money(remaining - amount)
        if new_total < PENNY * len(pending):
            raise HTTPException(
                status_code=400,
                detail="Сумма слишком велика для пересчёта графика — оформите полное погашение",
            )
        transfer = _create_payment_transfer(
            db, user_id, source, split_account, amount, paid_date, comment
        )
        for payment, new_amount in zip(pending, redistribute(new_total, len(pending))):
            payment.amount = new_amount

    _refresh_purchase_after_payments(db, purchase)
    db.commit()
    db.refresh(purchase)

    payments = _payments_by_purchase(db, [purchase.id]).get(purchase.id, [])
    return schemas.SplitPayOut(
        transaction_id=transfer.id,
        amount=amount,
        purchase=_purchase_out(purchase, payments, _today()),
    )
