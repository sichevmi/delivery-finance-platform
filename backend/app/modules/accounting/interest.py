"""Ежедневное начисление процентов по накопительным счетам («Сейв»).

Чистая бизнес-логика без зависимости от Celery: таск
``app.modules.accounting.tasks.accrue_daily_interest_task`` — тонкая обёртка,
поэтому всё считается и тестируется без брокера.

Семантика дня (все даты/время — naive UTC, как и в остальных моделях):

* ``day`` (D) — день, ЗА который начисляются проценты. По умолчанию — вчера
  UTC: beat запускает таск 26-го в 00:05 UTC → D = 25-е;
* база начисления — остаток на счёте на начало СЛЕДУЮЩЕГО дня (00:00 D+1):
  все операции дня D учтены, операции (D+1) 00:00 и позже — нет;
* ставка: promo (если ``promo_until >= D``) → conditional (если за D был
  расход на ``condition_account_id`` на сумму ``>= condition_amount``) →
  базовая; ставки хранятся в процентах годовых;
* ``amount = balance * rate / 100 / 365`` (ROUND_HALF_UP до копеек);
* запись: income, ``source='interest'``, ``is_system=True``, категория
  «Проценты по вкладу», ``occurred_at = D 00:00``, комментарий
  «Начисление % за <D> (ставка X%)». Операция редактируемая — ``is_system``
  только визуальная пометка «%»;
* идемпотентность: если за D начисление уже есть (``source='interest'`` в
  интервале [D 00:00, (D+1) 00:00)), счёт пропускается.
"""

import logging
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from app.modules.accounting import services
from app.modules.accounting.models import Account, Transaction
from sqlalchemy import func
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

INTEREST_SOURCE = "interest"
DAYS_IN_YEAR = Decimal("365")
PENNY = Decimal("0.01")
ZERO = Decimal("0.00")

# Тип условия по умолчанию: «был расход по счёту-условию за день».
DEFAULT_CONDITION_TYPE = "daily_spend"


def _to_decimal(value) -> Decimal:
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _to_decimal_opt(value) -> Optional[Decimal]:
    if value is None:
        return None
    return _to_decimal(value)


# ============================================================
# ДАТЫ И БАЛАНС
# ============================================================


def day_bounds(day: date) -> tuple[datetime, datetime]:
    """Границы дня D в naive UTC: [D 00:00, (D+1) 00:00)."""
    start = datetime.combine(day, time.min)
    return start, start + timedelta(days=1)


def default_day(now: Optional[datetime] = None) -> date:
    """День начисления по умолчанию — вчерашняя UTC-дата."""
    moment = now or datetime.utcnow()
    return (moment - timedelta(days=1)).date()


def balance_at(db: Session, account: Account, moment: datetime) -> Decimal:
    """Остаток на счёте на момент ``moment``.

    initial + income − expense + переводы: ``account_id`` (источник) → −,
    ``to_account_id`` (получатель) → +.

    Выдача кредита (``source='credit_disbursement'``) не учитывается: деньги
    ушли в банк как первый взнос, это не деньги пользователя — в базу
    начисления процентов они попадать не должны. Реверсивный кэшбэк
    (``source='bonus_redemption'``) — настоящие деньги на счёте: учитывается.
    """
    rows = (
        db.query(Transaction.kind, func.coalesce(func.sum(Transaction.amount), 0))
        .filter(
            Transaction.user_id == account.user_id,
            Transaction.account_id == account.id,
            Transaction.occurred_at < moment,
            services._without_non_balance_sources(),
        )
        .group_by(Transaction.kind)
        .all()
    )
    balance = _to_decimal(account.initial_balance)
    for kind, total in rows:
        amount = _to_decimal(total)
        if kind == "income":
            balance += amount
        else:
            # expense и transfer (account_id — счёт-источник перевода)
            balance -= amount
    incoming = (
        db.query(func.coalesce(func.sum(Transaction.amount), 0))
        .filter(
            Transaction.user_id == account.user_id,
            Transaction.to_account_id == account.id,
            Transaction.kind == "transfer",
            Transaction.occurred_at < moment,
        )
        .scalar()
    )
    balance += _to_decimal(incoming)
    return balance


def balance_for_day(db: Session, account: Account, day: date) -> Decimal:
    """База начисления за день D — остаток на 00:00 следующего дня (конец D)."""
    _, end = day_bounds(day)
    return balance_at(db, account, end)


# ============================================================
# СТАВКА
# ============================================================


def conditional_spend(db: Session, account: Account, day: date) -> Decimal:
    """Сумма расходов по счёту-условию за день D."""
    start, end = day_bounds(day)
    total = (
        db.query(func.coalesce(func.sum(Transaction.amount), 0))
        .filter(
            Transaction.user_id == account.user_id,
            Transaction.account_id == account.condition_account_id,
            Transaction.kind == "expense",
            Transaction.occurred_at >= start,
            Transaction.occurred_at < end,
        )
        .scalar()
    )
    return _to_decimal(total)


def condition_met(db: Session, account: Account, day: date) -> bool:
    """Выполнено ли условие для повышенной ставки за день D."""
    if account.condition_account_id is None:
        return False
    condition_type = account.condition_type or DEFAULT_CONDITION_TYPE
    if condition_type != DEFAULT_CONDITION_TYPE:
        return False
    spend = conditional_spend(db, account, day)
    if spend <= ZERO:
        return False
    threshold = _to_decimal_opt(account.condition_amount)
    if threshold is not None and spend < threshold:
        return False
    return True


def effective_rate(db: Session, account: Account, day: date) -> tuple[Optional[Decimal], str]:
    """Действующая ставка за день D и её вид: promo | conditional | base.

    Промо применяется только если заданы и ставка, и срок (``promo_until >= D``).
    Условная — только если задана и условие по счёту-условию выполнено.
    """
    promo_rate = _to_decimal_opt(account.interest_rate_promo)
    if (
        promo_rate is not None
        and promo_rate > ZERO
        and account.promo_until is not None
        and account.promo_until >= day
    ):
        return promo_rate, "promo"

    conditional_rate = _to_decimal_opt(account.interest_rate_conditional)
    if conditional_rate is not None and conditional_rate > ZERO and condition_met(db, account, day):
        return conditional_rate, "conditional"

    return _to_decimal_opt(account.interest_rate), "base"


def format_rate(rate: Decimal) -> str:
    """Ставка без хвостовых нулей: 13.000 → «13», 13.500 → «13.5»."""
    return format(Decimal(rate).normalize(), "f")


def compute_amount(balance: Decimal, rate: Decimal) -> Decimal:
    """Проценты за день: balance * rate% / 365, округление до копеек."""
    if balance <= ZERO or rate <= ZERO:
        return ZERO
    amount = balance * rate / Decimal("100") / DAYS_IN_YEAR
    return amount.quantize(PENNY, rounding=ROUND_HALF_UP)


# ============================================================
# НАЧИСЛЕНИЕ
# ============================================================


def interest_exists(db: Session, account: Account, day: date) -> bool:
    """Есть ли уже начисление процентов за день D по этому счёту."""
    start, end = day_bounds(day)
    return (
        db.query(Transaction.id)
        .filter(
            Transaction.user_id == account.user_id,
            Transaction.account_id == account.id,
            Transaction.source == INTEREST_SOURCE,
            Transaction.occurred_at >= start,
            Transaction.occurred_at < end,
        )
        .first()
        is not None
    )


def accrue_for_account(db: Session, account: Account, day: date) -> Optional[Transaction]:
    """Создаёт операцию-начисление за день D (или ``None``, если начислять нечего)."""
    if account.type != "savings" or account.is_archived:
        return None
    if (account.interest_payout or "daily") != "daily":
        return None
    if interest_exists(db, account, day):
        return None

    rate, _mode = effective_rate(db, account, day)
    if rate is None or rate <= ZERO:
        return None

    balance = balance_for_day(db, account, day)
    amount = compute_amount(balance, rate)
    if amount < PENNY:
        return None

    category = services.ensure_interest_category(db, account.user_id, commit=False)
    start, _ = day_bounds(day)
    transaction = Transaction(
        user_id=account.user_id,
        account_id=account.id,
        category_id=category.id,
        kind="income",
        amount=amount,
        occurred_at=start,
        comment=f"Начисление % за {day.isoformat()} (ставка {format_rate(rate)}%)",
        source=INTEREST_SOURCE,
        is_system=True,
    )
    db.add(transaction)
    return transaction


def accrue_daily_interest(db: Session, day: Optional[date] = None) -> dict:
    """Начисляет проценты по всем активным накопительным счетам за день ``day``.

    ``day`` по умолчанию — вчерашняя UTC-дата. Возвращает сводку
    (JSON-сериализуемую): ``{"day", "accounts", "accrued", "skipped"}``.
    Один commit на весь день: при ошибке откатывается всё и повторный запуск
    пересчитает (идемпотентность по ``source='interest'``).
    """
    target_day = day or default_day()
    accounts = (
        db.query(Account)
        .filter(Account.type == "savings", Account.is_archived.is_(False))
        .order_by(Account.id.asc())
        .all()
    )

    accrued = 0
    skipped = 0
    try:
        for account in accounts:
            transaction = accrue_for_account(db, account, target_day)
            if transaction is None:
                skipped += 1
            else:
                accrued += 1
        db.commit()
    except Exception:
        db.rollback()
        raise

    result = {
        "day": target_day.isoformat(),
        "accounts": len(accounts),
        "accrued": accrued,
        "skipped": skipped,
    }
    logger.info("💰 Interest accrual: %s", result)
    return result
