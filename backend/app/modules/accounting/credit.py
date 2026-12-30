"""«Кредит» — график платежей (аннуитет / дифференцированные), досрочное погашение.

Чистая логика (без БД): расчёт графика платежей с разбивкой на основной долг
(``principal``) и проценты (``interest``), остаток после платежа, пересчёт
графика после досрочного погашения, эффективные статусы строк графика.
Сервисный слой (график в БД, операции, эндпоинты) — в ``services.py``
и ``router.py``.

Правила:

* сумма кредита — ``S``, ставка — проценты годовых, месячная ставка
  ``r = rate / 100 / 12``, срок — ``n`` месяцев;
* аннуитет: ``P = S * r / (1 - (1 + r) ** -n)``, проценты месяца —
  ``остаток * r``, основной долг — ``P - interest``, остаток уменьшается
  на ``principal``; последний платёж — корректировка (закрывает остаток);
* дифференцированный: ``principal = S / n`` (равные доли), проценты —
  ``остаток * r``, платёж — ``principal + interest``;
* при ``r ≈ 0`` (ставка 0) аннуитет вырождается в ``S / n`` (fallback, чтобы
  не делить на ноль); при ``0.01%`` годовых работает общая формула;
* досрочное погашение: остаток уменьшается на сумму досрочки, график
  пересчитывается на те же даты;
* в БД ``status`` только ``pending`` / ``paid``; «просрочен» (``overdue``)
  вычисляется на чтении: ``pending`` и ``due_date < today``.
"""

import calendar
from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Iterable, Optional, Sequence
from uuid import uuid4

from app.modules.accounting import schemas
from app.modules.accounting.models import Account, Category, CreditPayment, Transaction
from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

PENNY = Decimal("0.01")
ZERO = Decimal("0.00")

MONTHS_IN_YEAR = 12
PERCENT = Decimal("100")
MAX_TERM_MONTHS = 600  # 50 лет — верхняя граница срока кредита
# Порог «нулевой» месячной ставки (0.01% годовых = 8.33e-6 — ещё не ноль).
ZERO_RATE_EPS = Decimal("1e-12")

ANNUITY = "annuity"
DIFFERENTIATED = "differentiated"
PAYMENT_TYPES = (ANNUITY, DIFFERENTIATED)

# Стратегии досрочного погашения: пересчитать платёж | сократить срок.
STRATEGY_PAYMENT = "payment"
STRATEGY_TERM = "term"
STRATEGIES = (STRATEGY_PAYMENT, STRATEGY_TERM)

# Происхождение операций, созданных кредитом (защищены от правки/удаления).
DISBURSEMENT_SOURCE = "credit_disbursement"  # выдача кредита (income)
PAYMENT_SOURCE = "credit_payment"  # погашение основного долга (transfer)
INTEREST_SOURCE = "credit_interest"  # проценты (expense)

# Эффективные статусы строки графика.
PENDING = "pending"
PAID = "paid"
OVERDUE = "overdue"

# Вид оплаты строки: раньше срока | в срок или позже.
PAID_EARLY = "early"
PAID_SCHEDULED = "scheduled"


# ============================================================
# ДЕНЬГИ И СТАВКИ
# ============================================================


def _to_decimal(value) -> Decimal:
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def money(value) -> Decimal:
    """Денежная сумма: 2 знака, округление ROUND_HALF_UP."""
    return _to_decimal(value).quantize(PENNY, rounding=ROUND_HALF_UP)


def monthly_rate(annual_rate) -> Decimal:
    """Месячная ставка из процентов годовых: 12 → 0.01 (1% в месяц)."""
    return Decimal(annual_rate) / PERCENT / MONTHS_IN_YEAR


def _zero_rate(rate: Decimal) -> bool:
    """Ставка вырождена в ноль (или отрицательна) — формула аннуитета неприменима."""
    return rate <= ZERO_RATE_EPS


def annuity_payment(amount, annual_rate, count: int) -> Decimal:
    """Размер аннуитетного платежа: ``S * r / (1 - (1 + r) ** -count)``.

    При ``r ≈ 0`` — fallback ``S / count`` (проценты нулевые, долг делится
    равными долями). Округление — до копеек (``ROUND_HALF_UP``), последний
    платёж графика корректируется.
    """
    amount = money(amount)
    if count <= 0 or amount <= ZERO:
        return ZERO
    rate = monthly_rate(annual_rate)
    if _zero_rate(rate):
        return money(amount / count)
    with localcontext() as ctx:
        ctx.prec = 28
        discount = Decimal(1) / (Decimal(1) + rate) ** count
        payment = amount * rate / (Decimal(1) - discount)
    return money(payment)


# ============================================================
# ДАТЫ ПЛАТЕЖЕЙ
# ============================================================


def add_months(day: date, months: int) -> date:
    """Дата через ``months`` месяцев: 31 января + 1 месяц → 28/29 февраля."""
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


def payment_dates(first_payment_date: date, count: int) -> list[date]:
    """Даты платежей: первая — ``first_payment_date``, далее +1 месяц (то же число).

    Дата первого платежа вводится вручную и может быть любой; следующие
    сохраняют её число (31-е в коротком месяце → последний день месяца).
    """
    if count <= 0:
        return []
    return [add_months(first_payment_date, i) for i in range(count)]


def validate_params(term_months: int, payment_type: str) -> None:
    """Проверяет срок и тип платежей (``ValueError`` при ошибке)."""
    if term_months is None or not (1 <= term_months <= MAX_TERM_MONTHS):
        raise ValueError(f"Срок кредита должен быть от 1 до {MAX_TERM_MONTHS} месяцев")
    if payment_type not in PAYMENT_TYPES:
        raise ValueError("Тип платежей: annuity (аннуитет) или differentiated (дифференцированный)")


# ============================================================
# ГРАФИК ПЛАТЕЖЕЙ
# ============================================================


def monthly_interest(balance, rate: Decimal) -> Decimal:
    """Проценты за месяц: ``остаток * r``, до копеек (``ROUND_HALF_UP``)."""
    balance = money(balance)
    if balance <= ZERO or rate <= ZERO:
        return ZERO
    return money(balance * rate)


def _row(index: int, due_date: date, principal: Decimal, interest: Decimal, balance) -> dict:
    """Строка графика: платёж = основной долг + проценты, остаток после платежа."""
    principal = money(principal)
    interest = money(interest)
    return {
        "index": index,
        "due_date": due_date,
        "amount": money(principal + interest),
        "principal": principal,
        "interest": interest,
        "balance_after": money(balance),
    }


def _annuity_schedule(
    balance: Decimal, rate: Decimal, dates: Sequence[date], payment: Decimal
) -> list[dict]:
    """Аннуитетный график: равные платежи, последний закрывает остаток.

    Проценты месяца — на остаток долга, основной долг — ``платёж - проценты``.
    Если платёж не покрывает проценты, строка закрывает остаток целиком;
    остаток 0 → график обрывается.
    """
    rows: list[dict] = []
    current = money(balance)
    total = len(dates)
    for position, due_date in enumerate(dates, start=1):
        interest = monthly_interest(current, rate)
        if position == total:
            principal = current
        else:
            principal = money(payment - interest)
            if principal <= ZERO or principal > current:
                principal = current
        current = money(current - principal)
        rows.append(_row(position, due_date, principal, interest, current))
        if current <= ZERO:
            break
    return rows


def _differentiated_schedule(balance: Decimal, rate: Decimal, dates: Sequence[date]) -> list[dict]:
    """Дифференцированный график: равные доли долга, проценты на остаток."""
    rows: list[dict] = []
    current = money(balance)
    total = len(dates)
    share = money(current / total) if total else ZERO
    for position, due_date in enumerate(dates, start=1):
        interest = monthly_interest(current, rate)
        if position == total:
            principal = current
        else:
            principal = share if share < current else current
        current = money(current - principal)
        rows.append(_row(position, due_date, principal, interest, current))
        if current <= ZERO:
            break
    return rows


def build_schedule(
    amount,
    annual_rate,
    term_months: int,
    first_payment_date: date,
    payment_type: str = ANNUITY,
) -> list[dict]:
    """График платежей по кредиту.

    Строка — ``{"index", "due_date", "amount", "principal", "interest",
    "balance_after"}``; ``amount = principal + interest``; сумма
    ``principal`` всех строк равна сумме кредита (последний платёж —
    корректировка «хвоста» копеек).
    """
    validate_params(term_months, payment_type)
    balance = money(amount)
    if balance <= ZERO:
        return []
    rate = monthly_rate(annual_rate)
    dates = payment_dates(first_payment_date, term_months)
    if payment_type == DIFFERENTIATED:
        return _differentiated_schedule(balance, rate, dates)
    payment = annuity_payment(balance, annual_rate, len(dates))
    return _annuity_schedule(balance, rate, dates, payment)


def totals(rows: Iterable[dict]) -> dict:
    """Итоги графика: платёж (первый), всего процентов, всего к оплате."""
    rows = list(rows)
    total_interest = ZERO
    total_payment = ZERO
    for row in rows:
        total_interest += money(row["interest"])
        total_payment += money(row["amount"])
    return {
        "monthly_payment": money(rows[0]["amount"]) if rows else ZERO,
        "total_interest": money(total_interest),
        "total_payment": money(total_payment),
    }


def preview(
    amount,
    annual_rate,
    term_months: int,
    first_payment_date: date,
    payment_type: str = ANNUITY,
) -> dict:
    """Предпросмотр кредита: график + итоги (для ``POST /credit/preview``)."""
    rows = build_schedule(amount, annual_rate, term_months, first_payment_date, payment_type)
    summary = totals(rows)
    return {
        "amount": money(amount),
        "interest_rate": Decimal(annual_rate),
        "term_months": term_months,
        "payment_type": payment_type,
        "first_payment_date": first_payment_date,
        "monthly_payment": summary["monthly_payment"],
        "total_interest": summary["total_interest"],
        "total_payment": summary["total_payment"],
        "schedule": rows,
    }


# ============================================================
# ДОСРОЧНОЕ ПОГАШЕНИЕ
# ============================================================


def validate_strategy(strategy: str) -> None:
    """Проверяет стратегию досрочного погашения (``ValueError`` при ошибке)."""
    if strategy not in STRATEGIES:
        raise ValueError("Стратегия досрочного погашения: payment или term")


def pending_principal(pending: Sequence[dict]) -> Decimal:
    """Остаток основного долга по неоплаченным строкам графика."""
    total = ZERO
    for row in pending:
        total += money(row["principal"])
    return money(total)


def rebuild_pending(
    pending: Sequence[dict],
    amount,
    annual_rate,
    payment_type: str = ANNUITY,
    strategy: str = STRATEGY_PAYMENT,
) -> list[dict]:
    """Пересчёт неоплаченных строк графика после досрочного погашения.

    ``pending`` — неоплаченные строки в порядке дат (``{"due_date",
    "principal", ...}``); ``amount`` — сумма досрочки (идёт в основной долг).
    Даты сохраняются: остаток ``сумма_pending.principal - amount``
    раскладывается заново на те же даты.

    * ``annuity`` — новый платёж ``P = S' * r / (1 - (1 + r) ** -k)`` на
      ``k`` оставшихся дат, последняя строка — корректировка «хвоста»;
    * ``differentiated`` — равные доли нового остатка, проценты на остаток;
    * если остаток погашен полностью — возвращается пустой список
      (вызывающий закрывает все строки).

    ``strategy='term'`` (сохранение платежа и сокращение срока) пока не
    поддерживается — ``ValueError``.
    """
    validate_strategy(strategy)
    if strategy == STRATEGY_TERM:
        raise ValueError("Сокращение срока пока не поддерживается — используйте strategy='payment'")
    balance = pending_principal(pending)
    amount = money(amount)
    if amount <= ZERO:
        raise ValueError("Сумма досрочного погашения должна быть больше нуля")
    if amount > balance:
        raise ValueError(f"Сумма больше остатка основного долга: остаток {balance}")
    new_balance = money(balance - amount)
    if new_balance <= ZERO:
        return []
    rate = monthly_rate(annual_rate)
    dates = [row["due_date"] for row in pending]
    if payment_type == DIFFERENTIATED:
        return _differentiated_schedule(new_balance, rate, dates)
    payment = annuity_payment(new_balance, annual_rate, len(dates))
    return _annuity_schedule(new_balance, rate, dates, payment)


# ============================================================
# ФАКТИЧЕСКАЯ СУММА ПЛАТЕЖА (ОТКЛОНЕНИЕ ОТ ГРАФИКА)
# ============================================================


def split_by_amount(row: dict, amount) -> tuple[Decimal, Decimal]:
    """Проценты — плановые (не пересчитываются), остаток суммы — в основной долг.

    ``amount`` меньше процентов → ``ValueError``.
    """
    actual = money(amount)
    interest = money(row["interest"])
    if actual <= ZERO:
        raise ValueError("Сумма платежа должна быть больше нуля")
    if actual < interest:
        raise ValueError(f"Сумма платежа меньше начисленных процентов: {interest}")
    return interest, money(actual - interest)


def apply_principal_delta(rows: Sequence[dict], delta) -> list[dict]:
    """Сдвиг основного долга по хвосту графика на отклонение факта от плана.

    ``delta > 0`` (переплата) — уменьшаем ``principal`` с последней строки
    каскадом (обнулилась — идём к предыдущей); ``delta < 0`` (недоплата) —
    увеличиваем ``principal`` последней строки. ``amount`` строки всегда
    ``principal + interest``, строки с ``amount = 0`` отбрасываются. Даты,
    проценты и ``balance_after`` строк не меняются.

    Переплата больше остатка основного долга → ``ValueError``.
    """
    result = [dict(row) for row in rows]
    deviation = money(delta)
    if deviation == ZERO:
        return result
    if deviation < ZERO:
        if not result:
            raise ValueError("Нет строк графика для корректировки")
        last = result[-1]
        last["principal"] = money(last["principal"] - deviation)
        last["amount"] = money(last["principal"] + last["interest"])
        return result
    rest = deviation
    for row in reversed(result):
        if rest <= ZERO:
            break
        principal = money(row["principal"])
        cut = rest if rest < principal else principal
        row["principal"] = money(principal - cut)
        row["amount"] = money(row["principal"] + row["interest"])
        rest = money(rest - cut)
    if rest > ZERO:
        raise ValueError("Сумма больше остатка основного долга")
    return [row for row in result if money(row["amount"]) > ZERO]


# ============================================================
# СТАТУСЫ И ПРОГРЕСС
# ============================================================


def effective_status(paid: bool, due_date: date, today: date) -> str:
    """Эффективный статус строки: ``paid`` | ``overdue`` | ``pending``."""
    if paid:
        return PAID
    return OVERDUE if due_date < today else PENDING


def paid_kind(paid: bool, paid_date: Optional[date], due_date: date) -> Optional[str]:
    """Вид оплаты: ``early`` (раньше даты платежа) | ``scheduled`` | ``None``."""
    if not paid or paid_date is None:
        return None
    return PAID_EARLY if paid_date < due_date else PAID_SCHEDULED


def progress(paid_principal, total_principal) -> float:
    """Доля погашенного основного долга, % (0..100, два знака)."""
    total = money(total_principal)
    if total <= ZERO:
        return 0.0
    value = money(paid_principal) / total * Decimal("100")
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def summarize(rows: Iterable[dict], today: date) -> dict:
    """Сводка по строкам графика: выплачено/осталось/прогресс/ближайший платёж.

    ``rows`` — строки с ключами ``principal``, ``interest``, ``amount``,
    ``due_date``, ``paid``, ``paid_date``, ``paid_amount`` (фактически
    уплачено; ``None`` — считаем по ``amount``). Возвращает словарь, который
    сервис раскладывает в поля ``AccountOut``.
    """
    rows = list(rows)
    principal_total = ZERO
    paid_amount = ZERO
    paid_principal = ZERO
    paid_interest = ZERO
    payments_paid = 0
    nearest_date = None
    nearest_amount = None
    for row in rows:
        principal_total += money(row["principal"])
        if not row.get("paid"):
            if nearest_date is None:
                nearest_date = row["due_date"]
                nearest_amount = money(row["amount"])
            continue
        payments_paid += 1
        paid_principal += money(row["principal"])
        paid_interest += money(row["interest"])
        paid_row = row.get("paid_amount")
        paid_amount += money(row["amount"] if paid_row is None else paid_row)
    summary = totals(rows)
    # Платёж по графику — первая неоплаченная строка (после фактических оплат
    # её сумма могла измениться), иначе первый платёж графика.
    monthly = nearest_amount if nearest_amount is not None else summary["monthly_payment"]
    return {
        "monthly_payment": monthly,
        "total_interest": summary["total_interest"],
        "total_payment": summary["total_payment"],
        "paid_amount": money(paid_amount),
        "paid_principal": money(paid_principal),
        "paid_interest": money(paid_interest),
        "payments_paid": payments_paid,
        "payments_total": len(rows),
        "progress": progress(paid_principal, principal_total),
        "debt": money(principal_total - paid_principal),
        "nearest_date": nearest_date,
        "nearest_amount": nearest_amount,
    }


# ============================================================
# СЕРВИСНЫЙ СЛОЙ (БД): ВЫДАЧА, ПЛАТЕЖИ, ДОСРОЧКА, ДЕТАЛИ
# ============================================================

CREDIT_TYPE = "credit"

# Системные категории, которые создаёт кредит (ищем по имени + виду операции).
CREDIT_INCOME_CATEGORY_NAME = "Получение кредита"
CREDIT_INTEREST_CATEGORY_NAME = "Проценты по кредиту"
_CATEGORY_ICONS = {"income": "banknote", "expense": "percent"}
_CATEGORY_COLORS = {"income": "#16a34a", "expense": "#ef4444"}

# Счета, с которых нельзя платить по кредиту (только cash / card / savings).
_FORBIDDEN_SOURCE_TYPES = (CREDIT_TYPE, "credit_card", "split")


def _today() -> date:
    """Текущая дата (UTC) — единая точка для сроков графика."""
    return datetime.utcnow().date()


def _start_of_day(day: date) -> datetime:
    """Полночь даты — ``occurred_at`` операций (время в БД не используется)."""
    return datetime.combine(day, time.min)


def _ensure_category(db: Session, user_id: int, name: str, kind: str) -> Category:
    """Системная категория по имени: ищем ``name`` + ``kind``, создаём при отсутствии."""
    category = (
        db.query(Category)
        .filter(Category.user_id == user_id, Category.kind == kind, Category.name == name)
        .first()
    )
    if category is not None:
        if not category.is_system:
            category.is_system = True
        if getattr(category, "is_archived", False):
            category.is_archived = False
    else:
        category = Category(
            user_id=user_id,
            name=name,
            kind=kind,
            icon=_CATEGORY_ICONS.get(kind),
            color=_CATEGORY_COLORS.get(kind),
            is_system=True,
        )
        db.add(category)
    db.flush()
    return category


def ensure_credit_income_category(db: Session, user_id: int) -> Category:
    """Категория «Получение кредита» (``income``, системная) — для выдачи кредита."""
    return _ensure_category(db, user_id, CREDIT_INCOME_CATEGORY_NAME, "income")


def ensure_credit_interest_category(db: Session, user_id: int) -> Category:
    """Категория «Проценты по кредиту» (``expense``, системная) — проценты графика."""
    return _ensure_category(db, user_id, CREDIT_INTEREST_CATEGORY_NAME, "expense")


def _get_credit_account(
    db: Session, user_id: int, account_id: int, allow_archived: bool = False
) -> Account:
    """Счёт типа «Кредит» пользователя: 404 — нет/чужой, 400 — другой тип/архив."""
    account = db.query(Account).filter(Account.id == account_id, Account.user_id == user_id).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Счёт не найден")
    if account.type != CREDIT_TYPE:
        raise HTTPException(status_code=400, detail="Счёт не является кредитом")
    if account.is_archived and not allow_archived:
        raise HTTPException(status_code=400, detail="Счёт в архиве — операции по нему недоступны")
    return account


def _resolve_source(
    db: Session, user_id: int, account: Account, from_account_id: Optional[int]
) -> Account:
    """Счёт-источник платежа: явный ``from_account_id`` или ``payment_account_id``."""
    source_id = from_account_id if from_account_id is not None else account.payment_account_id
    if source_id is None:
        raise HTTPException(status_code=400, detail="Укажите счёт-источник платежа")
    if source_id == account.id:
        raise HTTPException(status_code=400, detail="Нельзя платить по кредиту с него самого")
    source = db.query(Account).filter(Account.id == source_id, Account.user_id == user_id).first()
    if source is None:
        raise HTTPException(status_code=404, detail="Счёт-источник не найден")
    if source.type in _FORBIDDEN_SOURCE_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Платёж по кредиту возможен только с обычного счёта "
            "(наличные / карта / накопления)",
        )
    if source.is_archived:
        raise HTTPException(status_code=400, detail="Счёт-источник в архиве")
    return source


def _row_dict(payment: CreditPayment) -> dict:
    """Строка графика в формате чистой логики (``summarize`` / ``rebuild_pending``)."""
    return {
        "principal": money(payment.principal),
        "interest": money(payment.interest),
        "amount": money(payment.amount),
        "due_date": payment.due_date,
        "paid": bool(payment.paid),
        "paid_date": payment.paid_date,
        "paid_amount": money(payment.paid_amount) if payment.paid_amount is not None else None,
    }


def _load_schedule(db: Session, account_id: int) -> list[CreditPayment]:
    """Строки графика кредита в порядке дат платежей."""
    return (
        db.query(CreditPayment)
        .filter(CreditPayment.account_id == account_id)
        .order_by(CreditPayment.due_date.asc(), CreditPayment.id.asc())
        .all()
    )


def _schedule_out(payments: Sequence[CreditPayment], today: date) -> list[schemas.CreditPaymentOut]:
    """Строки графика для API: остаток основного долга после каждого платежа."""
    remaining = ZERO
    for payment in payments:
        remaining += money(payment.principal)
    result: list[schemas.CreditPaymentOut] = []
    for payment in payments:
        remaining = money(remaining - money(payment.principal))
        paid = bool(payment.paid)
        result.append(
            schemas.CreditPaymentOut(
                id=payment.id,
                account_id=payment.account_id,
                due_date=payment.due_date,
                amount=money(payment.amount),
                principal=money(payment.principal),
                interest=money(payment.interest),
                paid_amount=(
                    money(payment.paid_amount) if payment.paid_amount is not None else None
                ),
                balance_after=remaining,
                paid=paid,
                paid_date=payment.paid_date,
                status=effective_status(paid, payment.due_date, today),
                paid_kind=paid_kind(paid, payment.paid_date, payment.due_date),
                transaction_id=payment.transaction_id,
                interest_transaction_id=payment.interest_transaction_id,
            )
        )
    return result


def _insert_schedule(db: Session, account: Account, rows: Iterable[dict]) -> list[CreditPayment]:
    """Записывает строки графика в БД (все — неоплаченные)."""
    payments = [
        CreditPayment(
            user_id=account.user_id,
            account_id=account.id,
            due_date=row["due_date"],
            amount=money(row["amount"]),
            principal=money(row["principal"]),
            interest=money(row["interest"]),
            paid=False,
            paid_date=None,
            status=PENDING,
        )
        for row in rows
    ]
    db.add_all(payments)
    return payments


def has_payments(db: Session, user_id: int, account_id: int) -> bool:
    """Есть ли у кредита график платежей (любые строки)."""
    return (
        db.query(CreditPayment.id)
        .filter(CreditPayment.user_id == user_id, CreditPayment.account_id == account_id)
        .first()
        is not None
    )


def has_paid_payments(db: Session, user_id: int, account_id: int) -> bool:
    """Есть ли оплаченные строки графика (условия кредита уже «зафиксированы»)."""
    return (
        db.query(CreditPayment.id)
        .filter(
            CreditPayment.user_id == user_id,
            CreditPayment.account_id == account_id,
            CreditPayment.paid.is_(True),
        )
        .first()
        is not None
    )


def create_loan(db: Session, account: Account) -> list[CreditPayment]:
    """Создаёт выдачу кредита и график платежей для счёта ``type='credit'``.

    Выдача — ``income``-операция на ``account.payment_account_id``
    (``source='credit_disbursement'``, категория «Получение кредита»);
    график — строки ``acc_credit_payments``. Вызывается из
    ``services.create_account`` до ``commit`` (счёт уже в сессии и с ``id``).
    """
    rows = build_schedule(
        account.credit_limit,
        account.interest_rate,
        account.term_months,
        account.first_payment_date,
        account.payment_type or ANNUITY,
    )
    category = ensure_credit_income_category(db, account.user_id)
    disbursement = Transaction(
        user_id=account.user_id,
        account_id=account.payment_account_id,
        category_id=category.id,
        kind="income",
        amount=money(account.credit_limit),
        occurred_at=_start_of_day(_today()),
        comment=f"Выдача кредита «{account.name}»",
        source=DISBURSEMENT_SOURCE,
        is_system=True,
    )
    db.add(disbursement)
    db.flush()
    account.disbursement_transaction_id = disbursement.id
    payments = _insert_schedule(db, account, rows)
    db.flush()
    return payments


def reschedule(db: Session, account: Account) -> list[CreditPayment]:
    """Пересобирает график после изменения условий кредита (до первой оплаты).

    Строки графика удаляются и строятся заново по новым условиям; сумма
    ``credit_disbursement``-операции выдачи приводится к новому лимиту.
    """
    if has_paid_payments(db, account.user_id, account.id):
        raise HTTPException(
            status_code=400, detail="Условия кредита нельзя менять после первой оплаты"
        )
    db.query(CreditPayment).filter(
        CreditPayment.user_id == account.user_id, CreditPayment.account_id == account.id
    ).delete(synchronize_session=False)
    db.flush()
    if account.disbursement_transaction_id is not None:
        disbursement = (
            db.query(Transaction)
            .filter(
                Transaction.id == account.disbursement_transaction_id,
                Transaction.user_id == account.user_id,
            )
            .first()
        )
        if disbursement is not None:
            disbursement.amount = money(account.credit_limit)
    rows = build_schedule(
        account.credit_limit,
        account.interest_rate,
        account.term_months,
        account.first_payment_date,
        account.payment_type or ANNUITY,
    )
    payments = _insert_schedule(db, account, rows)
    db.flush()
    return payments


def _allocate_paid_amounts(payments: Sequence[CreditPayment], actual) -> list[Decimal]:
    """Раскладывает фактическую сумму по выбранным строкам графика.

    Первые строки получают плановые суммы, последняя — остаток; при
    недоплате уменьшение идёт с последней строки назад, но не ниже
    процентов строки (для строк с нулевыми процентами — минимум копейка,
    иначе ``amount = 0`` запрещён в БД).
    """
    planned = [money(payment.amount) for payment in payments]
    result = list(planned)
    if not result:
        return result
    rest = money(actual - sum(planned, ZERO))
    if rest >= ZERO:
        result[-1] = money(result[-1] + rest)
        return result
    cut = money(-rest)
    for index in range(len(result) - 1, -1, -1):
        if cut <= ZERO:
            break
        interest = money(payments[index].interest)
        floor = interest if interest > ZERO else PENNY
        room = money(result[index] - floor)
        if room <= ZERO:
            continue
        take = cut if cut < room else room
        result[index] = money(result[index] - take)
        cut = money(cut - take)
    if cut > ZERO:
        raise ValueError("Сумма платежа меньше начисленных процентов")
    return result


def _shift_pending_principal(
    db: Session, account: Account, paid_ids: Sequence[int], deviation
) -> None:
    """Сдвигает основной долг неоплаченных строк на отклонение факта от плана.

    Строки с ``amount = 0`` (после переплаты) удаляются. Недоплата по
    последнему платежу графика невозможна — 400.
    """
    deviation = money(deviation)
    if deviation == ZERO:
        return
    pending = [
        payment
        for payment in _load_schedule(db, account.id)
        if not payment.paid and payment.id not in paid_ids
    ]
    if deviation < ZERO and not pending:
        raise HTTPException(
            status_code=400, detail="Недоплата по последнему платежу графика невозможна"
        )
    rows = [{**_row_dict(payment), "id": payment.id} for payment in pending]
    try:
        adjusted = apply_principal_delta(rows, deviation)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    by_id = {row["id"]: row for row in adjusted}
    for payment in pending:
        row = by_id.get(payment.id)
        if row is None:
            db.delete(payment)
            continue
        payment.principal = money(row["principal"])
        payment.amount = money(row["amount"])


def pay(
    db: Session,
    user_id: int,
    account_id: int,
    payment_ids: Sequence[int],
    from_account_id: Optional[int] = None,
    paid_date: Optional[date] = None,
    comment: Optional[str] = None,
    amount=None,
) -> schemas.CreditPayOut:
    """Оплата строк графика: перевод основного долга + расход на проценты.

    Основной долг — ``transfer`` со счёта-источника на кредит
    (``source='credit_payment'``), проценты — ``expense`` на счёте-источнике
    (``source='credit_interest'``). Строки графика становятся ``paid``.

    ``amount`` — фактическая сумма платежа (``None`` — плановая сумма
    выбранных строк). Отклонение факта от плана уходит в основной долг:
    переплата уменьшает ``principal`` неоплаченных строк с конца графика
    каскадом, недоплата — увеличивает ``principal`` последней из них;
    проценты строк не пересчитываются.
    """
    if not payment_ids:
        raise HTTPException(status_code=400, detail="Выберите платежи для оплаты")
    account = _get_credit_account(db, user_id, account_id, allow_archived=True)
    ids = list(dict.fromkeys(payment_ids))
    payments = (
        db.query(CreditPayment)
        .filter(
            CreditPayment.user_id == user_id,
            CreditPayment.account_id == account.id,
            CreditPayment.id.in_(ids),
        )
        .order_by(CreditPayment.due_date.asc(), CreditPayment.id.asc())
        .all()
    )
    if len(payments) != len(ids):
        raise HTTPException(status_code=404, detail="Платёж графика не найден")
    if any(bool(payment.paid) for payment in payments):
        raise HTTPException(status_code=400, detail="Платёж графика уже оплачен")
    source = _resolve_source(db, user_id, account, from_account_id)
    pay_date = paid_date or _today()
    interest_category = ensure_credit_interest_category(db, user_id)
    plan_principal = ZERO
    plan_interest = ZERO
    for payment in payments:
        plan_principal = money(plan_principal + money(payment.principal))
        plan_interest = money(plan_interest + money(payment.interest))
    plan_total = money(plan_principal + plan_interest)
    actual = plan_total if amount is None else money(amount)
    if actual <= ZERO:
        raise HTTPException(status_code=400, detail="Сумма платежа должна быть больше нуля")
    if actual < plan_interest:
        raise HTTPException(
            status_code=400, detail=f"Сумма платежа меньше начисленных процентов: {plan_interest}"
        )
    deviation = money(actual - plan_total)
    paid_amounts = _allocate_paid_amounts(payments, actual)
    _shift_pending_principal(db, account, ids, deviation)
    total_principal = ZERO
    total_interest = ZERO
    transfer_id: Optional[int] = None
    interest_tx_id: Optional[int] = None
    for payment, paid_amount in zip(payments, paid_amounts):
        interest = money(payment.interest)
        principal = money(paid_amount - interest)
        transfer: Optional[Transaction] = None
        if principal > ZERO:
            transfer = Transaction(
                user_id=user_id,
                account_id=source.id,
                category_id=None,
                to_account_id=account.id,
                kind="transfer",
                amount=principal,
                occurred_at=_start_of_day(pay_date),
                comment=comment
                or f"Погашение кредита «{account.name}» {payment.due_date.isoformat()}",
                source=PAYMENT_SOURCE,
                is_system=True,
                transfer_group_id=str(uuid4()),
            )
            db.add(transfer)
            db.flush()
            total_principal = money(total_principal + principal)
            transfer_id = transfer_id or transfer.id
        interest_tx: Optional[Transaction] = None
        if interest > ZERO:
            interest_tx = Transaction(
                user_id=user_id,
                account_id=source.id,
                category_id=interest_category.id,
                kind="expense",
                amount=interest,
                occurred_at=_start_of_day(pay_date),
                comment=comment
                or f"Проценты по кредиту «{account.name}» {payment.due_date.isoformat()}",
                source=INTEREST_SOURCE,
                is_system=True,
            )
            db.add(interest_tx)
            db.flush()
            total_interest = money(total_interest + interest)
            interest_tx_id = interest_tx_id or interest_tx.id
        payment.principal = principal
        payment.amount = paid_amount
        payment.paid_amount = paid_amount
        payment.paid = True
        payment.paid_date = pay_date
        payment.status = PAID
        payment.transaction_id = transfer.id if transfer is not None else None
        payment.interest_transaction_id = interest_tx.id if interest_tx is not None else None
    db.commit()
    return schemas.CreditPayOut(
        transaction_id=transfer_id or interest_tx_id or 0,
        interest_transaction_id=interest_tx_id,
        amount=total_principal,
        principal=total_principal,
        interest=total_interest,
        deviation=deviation,
        schedule=_schedule_out(_load_schedule(db, account.id), _today()),
    )


def prepay(
    db: Session,
    user_id: int,
    account_id: int,
    amount,
    strategy: str = STRATEGY_PAYMENT,
    from_account_id: Optional[int] = None,
    paid_date: Optional[date] = None,
    comment: Optional[str] = None,
) -> schemas.CreditPayOut:
    """Досрочное погашение суммой: перевод на основной долг + пересчёт графика.

    Остаток основного долга уменьшается на ``amount``, неоплаченные строки
    пересчитываются на те же даты (``rebuild_pending``); при полном погашении
    все оставшиеся строки закрываются.
    """
    try:
        validate_strategy(strategy)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    account = _get_credit_account(db, user_id, account_id)
    pending_rows = [payment for payment in _load_schedule(db, account.id) if not payment.paid]
    if not pending_rows:
        raise HTTPException(status_code=400, detail="Нет неоплаченных платежей по кредиту")
    pending = [_row_dict(payment) for payment in pending_rows]
    try:
        new_rows = rebuild_pending(
            pending, amount, account.interest_rate, account.payment_type or ANNUITY, strategy
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    prepay_amount = money(amount)
    source = _resolve_source(db, user_id, account, from_account_id)
    pay_date = paid_date or _today()
    transfer = Transaction(
        user_id=user_id,
        account_id=source.id,
        category_id=None,
        to_account_id=account.id,
        kind="transfer",
        amount=prepay_amount,
        occurred_at=_start_of_day(pay_date),
        comment=comment or f"Досрочное погашение кредита «{account.name}»",
        source=PAYMENT_SOURCE,
        is_system=True,
        transfer_group_id=str(uuid4()),
    )
    db.add(transfer)
    db.flush()
    if not new_rows:
        for payment in pending_rows:
            payment.paid = True
            payment.paid_date = pay_date
            payment.status = PAID
            payment.transaction_id = transfer.id
    else:
        for payment in pending_rows:
            db.delete(payment)
        db.flush()
        _insert_schedule(db, account, new_rows)
    db.commit()
    return schemas.CreditPayOut(
        transaction_id=transfer.id,
        interest_transaction_id=None,
        amount=prepay_amount,
        principal=prepay_amount,
        interest=ZERO,
        schedule=_schedule_out(_load_schedule(db, account.id), _today()),
    )


def upcoming(
    db: Session, user_id: int, account_id: Optional[int] = None, limit: int = 10
) -> schemas.CreditUpcomingOut:
    """Ближайшие платежи по кредитам: агрегат pending-строк по датам (дашборд)."""
    query = db.query(
        CreditPayment.due_date,
        CreditPayment.amount,
        CreditPayment.principal,
        CreditPayment.interest,
    ).filter(CreditPayment.user_id == user_id, CreditPayment.status != PAID)
    if account_id is not None:
        _get_credit_account(db, user_id, account_id, allow_archived=True)
        query = query.filter(CreditPayment.account_id == account_id)
    grouped: dict[date, dict] = {}
    for due_date, amount, principal, interest in query.order_by(CreditPayment.due_date.asc()).all():
        bucket = grouped.setdefault(
            due_date, {"amount": ZERO, "principal": ZERO, "interest": ZERO, "count": 0}
        )
        bucket["amount"] = money(bucket["amount"] + money(amount))
        bucket["principal"] = money(bucket["principal"] + money(principal))
        bucket["interest"] = money(bucket["interest"] + money(interest))
        bucket["count"] += 1
    today = _today()
    items: list[schemas.CreditUpcomingItem] = []
    total = ZERO
    total_interest = ZERO
    for due_date in sorted(grouped)[: max(int(limit), 1)]:
        bucket = grouped[due_date]
        items.append(
            schemas.CreditUpcomingItem(
                date=due_date,
                amount=bucket["amount"],
                principal=bucket["principal"],
                interest=bucket["interest"],
                count=bucket["count"],
                is_overdue=due_date < today,
            )
        )
        total = money(total + bucket["amount"])
        total_interest = money(total_interest + bucket["interest"])
    return schemas.CreditUpcomingOut(items=items, total=total, total_interest=total_interest)


def stats(db: Session, user_id: int) -> dict[int, dict]:
    """Сводка по кредитам пользователя: ``{account_id: summarize(строки, today)}``."""
    rows = (
        db.query(CreditPayment)
        .filter(CreditPayment.user_id == user_id)
        .order_by(
            CreditPayment.account_id.asc(), CreditPayment.due_date.asc(), CreditPayment.id.asc()
        )
        .all()
    )
    grouped: dict[int, list[dict]] = {}
    for payment in rows:
        grouped.setdefault(payment.account_id, []).append(_row_dict(payment))
    today = _today()
    return {account_id: summarize(items, today) for account_id, items in grouped.items()}


def credit_detail(
    db: Session, user_id: int, account_id: int, today: Optional[date] = None
) -> schemas.CreditDetailOut:
    """Детали кредита: счёт со сводкой, график, ближайшие платежи, операции."""
    from app.modules.accounting import services

    day = today or _today()
    account = _get_credit_account(db, user_id, account_id, allow_archived=True)
    payments = _load_schedule(db, account.id)
    conditions = [
        Transaction.account_id == account.id,
        Transaction.to_account_id == account.id,
    ]
    if account.disbursement_transaction_id is not None:
        conditions.append(Transaction.id == account.disbursement_transaction_id)
    transactions = (
        db.query(Transaction)
        .filter(Transaction.user_id == user_id, or_(*conditions))
        .order_by(Transaction.occurred_at.desc(), Transaction.id.desc())
        .all()
    )
    return schemas.CreditDetailOut(
        account=services._account_out(account, ZERO, loan_stats=stats(db, user_id).get(account.id)),
        schedule=_schedule_out(payments, day),
        upcoming_payments=upcoming(db, user_id, account_id=account.id, limit=10).items,
        operations=[schemas.TransactionOut.model_validate(tx) for tx in transactions],
    )
