"""Бизнес-логика подсистемы «Домашняя бухгалтерия».

Модуль изолирован от deliveries/analytics: использует только ``get_db`` и
модели собственного пакета. Все запросы фильтруются по ``user_id``.
"""

import logging
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Optional
from uuid import uuid4

from app.modules.accounting import cashback
from app.modules.accounting import credit_card as cc
from app.modules.accounting import schemas
from app.modules.accounting.models import (
    Account,
    BonusAccount,
    BonusTransaction,
    Category,
    SplitPayment,
    SplitPurchase,
    Transaction,
)
from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

ZERO = Decimal("0.00")

MONTH_SHORT = ["Янв", "Фев", "Мар", "Апр", "Май", "Июн", "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек"]

# Иконки категорий — ключи lucide-react (kebab-case): фронтенд маппит ключ
# на компонент иконки и заливает цветом из ``color``. Раньше хранились эмодзи,
# миграция b2c3d4e5f6a7 переводит старые данные в ключи.
CATEGORY_COLORS = [
    "#ef4444",
    "#f97316",
    "#eab308",
    "#22c55e",
    "#14b8a6",
    "#3b82f6",
    "#6366f1",
    "#a855f7",
    "#ec4899",
]

DEFAULT_INCOME_CATEGORIES = [
    ("Зарплата", "briefcase", "#22c55e"),
    ("Фриланс", "laptop", "#3b82f6"),
    ("Подарки", "gift", "#ec4899"),
    ("Прочие доходы", "circle-plus", "#14b8a6"),
]

DEFAULT_EXPENSE_CATEGORIES = [
    ("Продукты", "shopping-cart", "#f97316"),
    ("Транспорт", "bus", "#3b82f6"),
    ("Жильё", "house", "#eab308"),
    ("Здоровье", "pill", "#ef4444"),
    ("Развлечения", "gamepad-2", "#a855f7"),
    ("Прочие расходы", "circle-minus", "#6366f1"),
]

# Системная категория, в которую падают начисления процентов по накопительному счёту.
INTEREST_CATEGORY_NAME = "Проценты по вкладу"
INTEREST_CATEGORY_ICON = "percent"
INTEREST_CATEGORY_COLOR = "#22c55e"


# ============================================================
# ВСПОМОГАТЕЛЬНОЕ
# ============================================================


def _to_decimal(value) -> Decimal:
    """Приводит значение из БД (Decimal/float/int/None) к Decimal."""
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _to_decimal_opt(value) -> Optional[Decimal]:
    """Как ``_to_decimal``, но ``None`` остаётся ``None`` (nullable-поля ставок)."""
    if value is None:
        return None
    return _to_decimal(value)


def _quantize(value: Decimal) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"))


def _normalize_dt(dt: datetime) -> datetime:
    """Все таймстампы в БД — naive UTC. TZ-aware приводим к UTC и снимаем tz."""
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def _date_range_bounds(
    date_from: Optional[date], date_to: Optional[date]
) -> tuple[Optional[datetime], Optional[datetime]]:
    """Границы периода [start, end) в naive UTC.

    ``date_from``/``date_to`` трактуются как UTC-даты и включительно.
    """
    start = datetime.combine(date_from, time.min) if date_from is not None else None
    end = datetime.combine(date_to, time.min) + timedelta(days=1) if date_to is not None else None
    return start, end


# ============================================================
# ДЕФОЛТНЫЕ КАТЕГОРИИ
# ============================================================


def ensure_defaults(db: Session, user_id: int) -> None:
    """Лениво создаёт набор базовых категорий при первом обращении пользователя."""
    existing = (
        db.query(Category)
        .filter(Category.user_id == user_id, Category.is_system.is_(False))
        .first()
    )
    if existing is not None:
        return

    for name, icon, color in DEFAULT_INCOME_CATEGORIES:
        db.add(Category(user_id=user_id, name=name, kind="income", icon=icon, color=color))
    for name, icon, color in DEFAULT_EXPENSE_CATEGORIES:
        db.add(Category(user_id=user_id, name=name, kind="expense", icon=icon, color=color))
    db.commit()
    ensure_interest_category(db, user_id)
    logger.info("✅ Accounting default categories created for user %s", user_id)


def ensure_system_category(
    db: Session,
    user_id: int,
    name: str,
    kind: str,
    icon: Optional[str] = None,
    color: Optional[str] = None,
    commit: bool = True,
) -> Category:
    """Системная категория по имени: ищем ``name`` + ``kind``, создаём при отсутствии.

    Поиск сначала по имени (в системе уже несколько системных категорий —
    проценты по вкладу, выдача кредита, проценты по кредиту — поэтому
    ``is_system`` больше не однозначен). Если по имени не нашли, допускаем
    fallback по ``is_system=True``, но только когда системная категория этого
    вида ровно одна (совместимость с переименованными категориями). Ручная
    категория с нужным именем помечается системной, архив снимается.
    """
    category = (
        db.query(Category)
        .filter(Category.user_id == user_id, Category.kind == kind, Category.name == name)
        .first()
    )
    if category is None:
        system_categories = (
            db.query(Category)
            .filter(
                Category.user_id == user_id,
                Category.kind == kind,
                Category.is_system.is_(True),
            )
            .limit(2)
            .all()
        )
        if len(system_categories) == 1:
            category = system_categories[0]

    if category is None:
        category = Category(
            user_id=user_id,
            name=name,
            kind=kind,
            icon=icon,
            color=color,
            is_system=True,
        )
        db.add(category)
    elif not category.is_system:
        category.is_system = True
    if category.is_archived:
        category.is_archived = False

    if commit:
        db.commit()
        db.refresh(category)
    else:
        db.flush()
    return category


def ensure_interest_category(db: Session, user_id: int, commit: bool = True) -> Category:
    """Возвращает системную категорию «Проценты по вкладу», создавая её при отсутствии."""
    return ensure_system_category(
        db,
        user_id,
        name=INTEREST_CATEGORY_NAME,
        kind="income",
        icon=INTEREST_CATEGORY_ICON,
        color=INTEREST_CATEGORY_COLOR,
        commit=commit,
    )


# ============================================================
# СЧЕТА
# ============================================================


def _get_account_or_404(db: Session, user_id: int, account_id: int) -> Account:
    account = db.query(Account).filter(Account.id == account_id, Account.user_id == user_id).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Счёт не найден")
    return account


def _has_split_purchases(db: Session, user_id: int, account_id: int) -> bool:
    """Есть ли по счёту покупки в сплит (активные или закрытые)."""
    return (
        db.query(SplitPurchase.id)
        .filter(SplitPurchase.user_id == user_id, SplitPurchase.account_id == account_id)
        .first()
        is not None
    )


def _account_balances(db: Session, user_id: int) -> dict[int, Decimal]:
    """Текущие балансы всех счетов пользователя.

    ``income`` → +, ``expense`` → −, ``transfer``: ``account_id`` (источник) → −,
    ``to_account_id`` (получатель) → +.

    Выдача кредита (``source='credit_disbursement'``) баланс не меняет: деньги
    ушли в банк как первый взнос, это не деньги пользователя (в списке операций
    она остаётся, но в суммы и остатки не входит). Реверсивный кэшбэк
    (``source='bonus_redemption'``) — настоящие деньги на счёте: баланс растёт.
    """
    rows = (
        db.query(
            Transaction.account_id,
            Transaction.kind,
            func.coalesce(func.sum(Transaction.amount), 0),
        )
        .filter(Transaction.user_id == user_id, _without_non_balance_sources())
        .group_by(Transaction.account_id, Transaction.kind)
        .all()
    )
    deltas: dict[int, Decimal] = {}
    for account_id, kind, total in rows:
        amount = _to_decimal(total)
        if kind == "income":
            deltas[account_id] = deltas.get(account_id, ZERO) + amount
        else:
            # expense и transfer (для перевода account_id — счёт-источник)
            deltas[account_id] = deltas.get(account_id, ZERO) - amount

    # Зачисления по переводам: to_account_id → +
    incoming = (
        db.query(
            Transaction.to_account_id,
            func.coalesce(func.sum(Transaction.amount), 0),
        )
        .filter(
            Transaction.user_id == user_id,
            Transaction.kind == "transfer",
            Transaction.to_account_id.isnot(None),
        )
        .group_by(Transaction.to_account_id)
        .all()
    )
    for account_id, total in incoming:
        deltas[account_id] = deltas.get(account_id, ZERO) + _to_decimal(total)
    return deltas


# Типы счетов без «начального остатка»: счёт открывается без денег, поэтому
# остаток считается только по операциям (кредитная карта — «минус долг»,
# кредит — «минус долг по графику», см. ``_account_out``).
_NO_INITIAL_BALANCE_TYPES = ("credit", "credit_card")


def _account_balance(account: Account, delta: Decimal) -> Decimal:
    """Баланс счёта: ``initial_balance + движения``.

    Для ``credit`` и ``credit_card`` начальный остаток не используется —
    баланс определяется только операциями.
    """
    if account.type in _NO_INITIAL_BALANCE_TYPES:
        return delta
    return _to_decimal(account.initial_balance) + delta


def _split_accounts_stats(db: Session, user_id: int) -> dict[int, dict]:
    """Долг и ближайший платёж по сплит-счетам пользователя.

    ``debt`` — сумма ``amount`` ещё не оплаченных (``status='pending'``) платежей
    активных покупок; ``nearest_*`` — ближайшая дата платежа и сумма всех
    pending-платежей на эту дату (агрегат по дате).
    """
    rows = (
        db.query(
            SplitPayment.account_id,
            SplitPayment.due_date,
            func.coalesce(func.sum(SplitPayment.amount), 0),
        )
        .join(SplitPurchase, SplitPayment.purchase_id == SplitPurchase.id)
        .filter(
            SplitPurchase.user_id == user_id,
            SplitPurchase.status == "active",
            SplitPayment.status == "pending",
        )
        .group_by(SplitPayment.account_id, SplitPayment.due_date)
        .order_by(SplitPayment.account_id.asc(), SplitPayment.due_date.asc())
        .all()
    )
    stats: dict[int, dict] = {}
    for account_id, due_date, total in rows:
        amount = _quantize(_to_decimal(total))
        item = stats.setdefault(
            account_id, {"debt": ZERO, "nearest_date": None, "nearest_amount": None}
        )
        item["debt"] = item["debt"] + amount
        if item["nearest_date"] is None:
            item["nearest_date"] = due_date
            item["nearest_amount"] = amount
    return stats


def _today() -> date:
    """Текущая дата (naive UTC — как и все таймстампы проекта)."""
    return datetime.utcnow().date()


def _credit_card_entries(db: Session, user_id: int, card_ids: list[int]) -> dict[int, dict]:
    """Движения по кредитным картам из операций.

    * ``charges`` — траты под грейс: ``expense`` по карте и переводы С карты
      (``kind='transfer'``, ``account_id`` = карта);
    * ``repayments`` — погашения: переводы НА карту (``to_account_id`` = карта)
      и ``income`` по карте (кроме выдачи кредита: ``source='credit_disbursement'``
      — это не погашение, деньги ушли в банк);
    * ``transfers`` — только переводы С карты (для лимита переводов);
    * ``operations`` — все операции по карте (для блока «Операции» в деталях).
    """
    entries: dict[int, dict] = {
        card_id: {"charges": [], "repayments": [], "transfers": [], "operations": []}
        for card_id in card_ids
    }
    if not card_ids:
        return entries

    transactions = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            or_(
                Transaction.account_id.in_(card_ids),
                Transaction.to_account_id.in_(card_ids),
            ),
        )
        .order_by(Transaction.occurred_at.desc(), Transaction.id.desc())
        .all()
    )
    category_names = dict(db.query(Category.id, Category.name).filter(Category.user_id == user_id))
    account_names = dict(db.query(Account.id, Account.name).filter(Account.user_id == user_id))

    for tx in transactions:
        amount = _quantize(_to_decimal(tx.amount))
        occurred_on = tx.occurred_at.date()
        entry = cc.CreditEntry(occurred_on=occurred_on, amount=amount)
        source = entries.get(tx.account_id)
        target = entries.get(tx.to_account_id) if tx.to_account_id is not None else None

        if tx.kind == "income":
            # Выдача кредита — не погашение карты: деньги ушли в банк
            if source is not None and tx.source != LOAN_DISBURSEMENT_SOURCE:
                source["repayments"].append(entry)
        elif tx.kind == "expense":
            if source is not None:
                source["charges"].append(
                    {
                        "id": tx.id,
                        "kind": tx.kind,
                        "amount": amount,
                        "occurred_at": tx.occurred_at,
                        "comment": tx.comment,
                        "category_id": tx.category_id,
                        "category_name": category_names.get(tx.category_id),
                        "to_account_id": None,
                        "to_account_name": None,
                    }
                )
        elif tx.kind == "transfer":
            if source is not None:
                source["charges"].append(
                    {
                        "id": tx.id,
                        "kind": tx.kind,
                        "amount": amount,
                        "occurred_at": tx.occurred_at,
                        "comment": tx.comment,
                        "category_id": None,
                        "category_name": None,
                        "to_account_id": tx.to_account_id,
                        "to_account_name": account_names.get(tx.to_account_id),
                    }
                )
                source["transfers"].append(entry)
            if target is not None:
                target["repayments"].append(entry)

        for card_id in (tx.account_id, tx.to_account_id):
            if card_id in entries:
                entries[card_id]["operations"].append(tx)
    return entries


def _credit_card_stats(db: Session, user_id: int, today: Optional[date] = None) -> dict[int, dict]:
    """Агрегаты по кредитным картам: сводка (долг/выписки/грейс) и лимит переводов."""
    day = today or _today()
    cards = (
        db.query(Account)
        .filter(Account.user_id == user_id, Account.type == "credit_card")
        .order_by(Account.id.asc())
        .all()
    )
    if not cards:
        return {}
    entries = _credit_card_entries(db, user_id, [card.id for card in cards])
    stats: dict[int, dict] = {}
    for card in cards:
        item = entries[card.id]
        charges = [
            cc.CreditEntry(occurred_on=charge["occurred_at"].date(), amount=charge["amount"])
            for charge in item["charges"]
        ]
        snapshot = cc.credit_snapshot(charges, item["repayments"], day)
        spent, remaining, progress = cc.transfer_limit_state(
            item["transfers"], _to_decimal_opt(card.transfer_limit), day
        )
        stats[card.id] = {
            "snapshot": snapshot,
            "statement_date": cc.last_statement_date(day),
            "spent": spent,
            "remaining": remaining,
            "progress": progress,
            "entries": item,
        }
    return stats


def _credit_accounts_stats(db: Session, user_id: int) -> dict[int, dict]:
    """Сводка по кредитам (``type='credit'``): ``{account_id: summarize(...)}``.

    Долг, прогресс погашения, ближайший платёж и итоги графика считаются
    чистой логикой ``credit.summarize`` по строкам ``acc_credit_payments``.
    """
    from app.modules.accounting import credit as credit_module

    return credit_module.stats(db, user_id)


def _account_out(
    account: Account,
    balance: Decimal,
    split_stats: Optional[dict] = None,
    credit_stats: Optional[dict] = None,
    loan_stats: Optional[dict] = None,
    bonus_account: Optional[BonusAccount] = None,
) -> schemas.AccountOut:
    is_split = account.type == "split"
    is_credit = account.type == "credit_card"
    is_loan = account.type == "credit"
    credit_limit = _to_decimal_opt(account.credit_limit)
    debt = available = nearest_date = nearest_amount = None
    statement_date = grace_days_left = grace_burned = None
    transfer_spent = transfer_remaining = transfer_progress = None
    monthly_payment = total_interest = total_payment = None
    paid_amount = paid_principal = paid_interest = None
    payments_paid = payments_total = progress = None
    if is_split:
        stats = split_stats or {}
        debt = _quantize(_to_decimal(stats.get("debt", ZERO)))
        available = _quantize(credit_limit - debt) if credit_limit is not None else None
        nearest_date = stats.get("nearest_date")
        nearest_amount = stats.get("nearest_amount")
    elif is_credit:
        stats = credit_stats or {}
        snapshot = stats.get("snapshot")
        if snapshot is not None:
            debt = snapshot.debt
            available = cc.credit_available(credit_limit, debt)
            nearest_date = snapshot.next_payment_due_date
            nearest_amount = snapshot.next_payment_amount
            grace_days_left = snapshot.grace_days_left
            grace_burned = snapshot.grace_burned
        statement_date = stats.get("statement_date")
        transfer_spent = stats.get("spent", ZERO)
        transfer_remaining = stats.get("remaining")
        transfer_progress = stats.get("progress")
    elif is_loan:
        stats = loan_stats or {}
        debt = _quantize(_to_decimal(stats.get("debt", ZERO)))
        # Кредит — обязательство: баланс счёта показываем отрицательным (минус долг)
        balance = -debt
        nearest_date = stats.get("nearest_date")
        nearest_amount = stats.get("nearest_amount")
        monthly_payment = stats.get("monthly_payment")
        total_interest = stats.get("total_interest")
        total_payment = stats.get("total_payment")
        paid_amount = stats.get("paid_amount")
        paid_principal = stats.get("paid_principal")
        paid_interest = stats.get("paid_interest")
        payments_paid = stats.get("payments_paid")
        payments_total = stats.get("payments_total")
        progress = stats.get("progress")
    return schemas.AccountOut(
        id=account.id,
        name=account.name,
        type=account.type,
        currency=account.currency,
        initial_balance=(
            ZERO
            if account.type in _NO_INITIAL_BALANCE_TYPES
            else _to_decimal(account.initial_balance)
        ),
        balance=_quantize(balance),
        interest_rate=_to_decimal_opt(account.interest_rate),
        interest_rate_promo=_to_decimal_opt(account.interest_rate_promo),
        promo_until=account.promo_until,
        interest_rate_conditional=_to_decimal_opt(account.interest_rate_conditional),
        condition_account_id=account.condition_account_id,
        interest_payout=account.interest_payout or "daily",
        condition_type=account.condition_type,
        condition_amount=_to_decimal_opt(account.condition_amount),
        credit_limit=credit_limit,
        payment_account_id=account.payment_account_id,
        funding_account_id=account.funding_account_id,
        funding_enabled=bool(account.funding_enabled),
        funding_limit=_to_decimal_opt(account.funding_limit),
        debt=debt,
        available=available,
        nearest_payment_date=nearest_date,
        nearest_payment_amount=nearest_amount,
        statement_day=account.statement_day,
        payment_day=account.payment_day,
        grace_period_days=account.grace_period_days,
        transfer_limit=_to_decimal_opt(account.transfer_limit),
        statement_date=statement_date,
        grace_days_left=grace_days_left,
        grace_burned=grace_burned,
        transfer_limit_spent=transfer_spent,
        transfer_limit_remaining=transfer_remaining,
        transfer_limit_progress=transfer_progress,
        term_months=account.term_months,
        payment_type=account.payment_type,
        first_payment_date=account.first_payment_date,
        monthly_payment=_to_decimal_opt(monthly_payment),
        total_interest=_to_decimal_opt(total_interest),
        total_payment=_to_decimal_opt(total_payment),
        paid_amount=_to_decimal_opt(paid_amount),
        paid_principal=_to_decimal_opt(paid_principal),
        paid_interest=_to_decimal_opt(paid_interest),
        payments_paid=payments_paid,
        payments_total=payments_total,
        progress=progress,
        bonus_program=bonus_account.program if bonus_account is not None else None,
        bonus_points=bonus_account.points_balance if bonus_account is not None else None,
        is_archived=account.is_archived,
        created_at=account.created_at,
        updated_at=account.updated_at,
    )


def _validate_condition_account(
    db: Session, user_id: int, condition_account_id: Optional[int], self_id: Optional[int] = None
) -> None:
    """Проверяет счёт-условие: существует у пользователя, не в архиве, не сам счёт."""
    if condition_account_id is None:
        return
    if self_id is not None and condition_account_id == self_id:
        raise HTTPException(
            status_code=400, detail="Счёт-условие не может совпадать с самим накопительным счётом"
        )
    account = (
        db.query(Account)
        .filter(Account.id == condition_account_id, Account.user_id == user_id)
        .first()
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Счёт-условие не найден")
    if account.is_archived:
        raise HTTPException(status_code=400, detail="Счёт-условие в архиве — выберите другой счёт")


def _validate_payment_account(
    db: Session, user_id: int, payment_account_id: Optional[int], self_id: Optional[int] = None
) -> None:
    """Проверяет счёт-источник платежей (сплит/кредитная карта).

    Требования: существует у пользователя, не в архиве, не сплит-счёт,
    не кредитная карта, не кредит и не сам счёт.
    """
    if payment_account_id is None:
        return
    if self_id is not None and payment_account_id == self_id:
        raise HTTPException(
            status_code=400, detail="Счёт для платежей не может совпадать с самим счётом"
        )
    account = (
        db.query(Account)
        .filter(Account.id == payment_account_id, Account.user_id == user_id)
        .first()
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Счёт для платежей не найден")
    if account.is_archived:
        raise HTTPException(
            status_code=400, detail="Счёт для платежей в архиве — выберите другой счёт"
        )
    if account.type == "split":
        raise HTTPException(status_code=400, detail="Счёт для платежей не может быть сплит-счётом")
    if account.type == "credit_card":
        raise HTTPException(
            status_code=400, detail="Счёт для платежей не может быть кредитной картой"
        )
    if account.type == "credit":
        raise HTTPException(status_code=400, detail="Счёт для платежей не может быть кредитом")


# Поля условий кредитной карты: доступны только для type='credit_card'.
_CREDIT_CARD_TERM_FIELDS = (
    "statement_day",
    "payment_day",
    "grace_period_days",
    "transfer_limit",
)


def _validate_credit_card_terms(statement_day: Optional[int], payment_day: Optional[int]) -> None:
    """Дата выписки и дата платежа по кредитной карте фиксированы: 8-е и 1-е число."""
    if statement_day is not None and statement_day != cc.STATEMENT_DAY:
        raise HTTPException(
            status_code=400, detail="Дата выписки по кредитной карте фиксирована — 8-е число"
        )
    if payment_day is not None and payment_day != cc.PAYMENT_DAY:
        raise HTTPException(
            status_code=400, detail="Дата платежа по кредитной карте фиксирована — 1-е число"
        )


def _reset_credit_card_terms(account: Account) -> None:
    """Сбрасывает условия кредитной карты при смене типа счёта."""
    account.statement_day = None
    account.payment_day = None
    account.grace_period_days = None
    account.transfer_limit = None


# Поля условий кредита: доступны только для type='credit'.
_LOAN_TERM_FIELDS = ("term_months", "payment_type", "first_payment_date")


def _validate_loan_terms(
    db: Session,
    user_id: int,
    credit_limit: Optional[Decimal],
    interest_rate: Optional[Decimal],
    term_months: Optional[int],
    payment_type: Optional[str],
    first_payment_date: Optional[date],
    payment_account_id: Optional[int],
    self_id: Optional[int] = None,
) -> None:
    """Проверяет обязательные условия счёта «Кредит» (``type='credit'``).

    Все шесть условий обязательны (сумма, ставка, срок, тип платежей, дата
    первого платежа, счёт для платежей), срок/тип платежей — по правилам
    ``credit.validate_params``.
    """
    from app.modules.accounting import credit as credit_module

    if credit_limit is None:
        raise HTTPException(status_code=400, detail="Для счёта «Кредит» укажите сумму кредита")
    if _to_decimal(credit_limit) <= ZERO:
        raise HTTPException(status_code=400, detail="Сумма кредита должна быть больше нуля")
    if interest_rate is None:
        raise HTTPException(status_code=400, detail="Для счёта «Кредит» укажите ставку")
    if term_months is None:
        raise HTTPException(status_code=400, detail="Для счёта «Кредит» укажите срок в месяцах")
    if payment_type is None:
        raise HTTPException(
            status_code=400,
            detail="Для счёта «Кредит» укажите тип платежей (annuity или differentiated)",
        )
    if first_payment_date is None:
        raise HTTPException(
            status_code=400, detail="Для счёта «Кредит» укажите дату первого платежа"
        )
    if payment_account_id is None:
        raise HTTPException(status_code=400, detail="Для счёта «Кредит» укажите счёт для платежей")
    try:
        credit_module.validate_params(term_months, payment_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _validate_payment_account(db, user_id, payment_account_id, self_id=self_id)


def _reset_loan_terms(account: Account) -> None:
    """Сбрасывает условия кредита при смене типа счёта."""
    account.term_months = None
    account.payment_type = None
    account.first_payment_date = None


def _validate_funding_account(
    db: Session,
    user_id: int,
    funding_account_id: Optional[int],
    funding_enabled: bool = False,
    self_id: Optional[int] = None,
) -> None:
    """Проверяет счёт-источник авто-пополнения карты.

    Требования: авто-пополнение включается только вместе со счётом-источником;
    источник существует у пользователя, не в архиве, не сам счёт, имеет тип
    ``savings`` и не образует цикл ссылок ``funding_account_id``.
    """
    if funding_enabled and funding_account_id is None:
        raise HTTPException(
            status_code=400, detail="Укажите счёт-источник для авто-пополнения карты"
        )
    if funding_account_id is None:
        return
    if self_id is not None and funding_account_id == self_id:
        raise HTTPException(
            status_code=400, detail="Счёт-источник не может совпадать с самим счётом"
        )
    account = (
        db.query(Account)
        .filter(Account.id == funding_account_id, Account.user_id == user_id)
        .first()
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Счёт-источник авто-пополнения не найден")
    if account.is_archived:
        raise HTTPException(
            status_code=400, detail="Счёт-источник авто-пополнения в архиве — выберите другой счёт"
        )
    if account.type != "savings":
        raise HTTPException(
            status_code=400,
            detail="Счёт-источник авто-пополнения должен быть накопительным счётом",
        )
    _ensure_no_funding_cycle(db, user_id, self_id, funding_account_id)


def _ensure_no_funding_cycle(
    db: Session, user_id: int, self_id: Optional[int], funding_account_id: int
) -> None:
    """Защита от циклов: карта → счёт-источник → ... → снова карта."""
    if self_id is None:
        return
    seen = {funding_account_id}
    current = funding_account_id
    while current is not None:
        next_id = (
            db.query(Account.funding_account_id)
            .filter(Account.id == current, Account.user_id == user_id)
            .scalar()
        )
        if next_id is None or next_id in seen:
            return
        if next_id == self_id:
            raise HTTPException(
                status_code=400,
                detail="Авто-пополнение образует цикл — выберите другой счёт-источник",
            )
        seen.add(next_id)
        current = next_id


def _reject_funding_fields(
    funding_account_id: Optional[int],
    funding_enabled: Optional[bool],
    funding_limit: Optional[Decimal],
) -> None:
    """Авто-пополнение доступно только для счёта «Карта»."""
    if funding_account_id is not None or funding_enabled or funding_limit is not None:
        raise HTTPException(
            status_code=400, detail="Авто-пополнение доступно только для счёта «Карта»"
        )


def _reset_funding_fields(account: Account) -> None:
    """Сбрасывает авто-пополнение при смене типа счёта."""
    account.funding_account_id = None
    account.funding_enabled = False
    account.funding_limit = None


def _clear_funding_refs(db: Session, user_id: int, account_id: int) -> None:
    """Снимает ссылки авто-пополнения с карт, пополнявшихся с этого счёта."""
    db.query(Account).filter(
        Account.user_id == user_id, Account.funding_account_id == account_id
    ).update(
        {Account.funding_account_id: None, Account.funding_enabled: False},
        synchronize_session=False,
    )


def list_accounts(
    db: Session, user_id: int, include_archived: bool = False
) -> list[schemas.AccountOut]:
    query = db.query(Account).filter(Account.user_id == user_id)
    if not include_archived:
        query = query.filter(Account.is_archived.is_(False))
    accounts = query.order_by(Account.id.asc()).all()
    deltas = _account_balances(db, user_id)
    split_stats = _split_accounts_stats(db, user_id)
    credit_stats = _credit_card_stats(db, user_id)
    loan_stats = _credit_accounts_stats(db, user_id)
    bonus_accounts = cashback.bonus_accounts_map(db, user_id)
    result = []
    for a in accounts:
        balance = _account_balance(a, deltas.get(a.id, ZERO))
        result.append(
            _account_out(
                a,
                balance,
                split_stats.get(a.id),
                credit_stats.get(a.id),
                loan_stats.get(a.id),
                bonus_accounts.get(a.id),
            )
        )
    return result


def create_account(db: Session, user_id: int, data: schemas.AccountCreate) -> schemas.AccountOut:
    _validate_condition_account(db, user_id, data.condition_account_id)
    if data.type == "card":
        _validate_funding_account(
            db, user_id, data.funding_account_id, funding_enabled=data.funding_enabled
        )
    else:
        _reject_funding_fields(data.funding_account_id, data.funding_enabled, data.funding_limit)
    has_credit_terms = any(getattr(data, field) is not None for field in _CREDIT_CARD_TERM_FIELDS)
    has_loan_terms = any(getattr(data, field) is not None for field in _LOAN_TERM_FIELDS)
    if data.type == "split":
        if data.credit_limit is None:
            raise HTTPException(status_code=400, detail="Для счёта «Сплит» укажите кредитный лимит")
        if has_credit_terms:
            raise HTTPException(
                status_code=400,
                detail="Условия кредитной карты доступны только для типа «Кредитная карта»",
            )
        _validate_payment_account(db, user_id, data.payment_account_id)
    elif data.type == "credit_card":
        if data.credit_limit is None:
            raise HTTPException(
                status_code=400, detail="Для кредитной карты укажите кредитный лимит"
            )
        _validate_credit_card_terms(data.statement_day, data.payment_day)
        _validate_payment_account(db, user_id, data.payment_account_id)
    elif data.type == "credit":
        if has_credit_terms:
            raise HTTPException(
                status_code=400,
                detail="Условия кредитной карты доступны только для типа «Кредитная карта»",
            )
        _validate_loan_terms(
            db,
            user_id,
            credit_limit=data.credit_limit,
            interest_rate=data.interest_rate,
            term_months=data.term_months,
            payment_type=data.payment_type,
            first_payment_date=data.first_payment_date,
            payment_account_id=data.payment_account_id,
        )
    elif (
        data.credit_limit is not None
        or data.payment_account_id is not None
        or has_credit_terms
        or has_loan_terms
    ):
        raise HTTPException(
            status_code=400,
            detail="Кредитный лимит, счёт для платежей и условия кредитной карты доступны "
            "только для счетов «Сплит» и «Кредитная карта»",
        )
    is_split = data.type == "split"
    is_credit = data.type == "credit_card"
    is_loan = data.type == "credit"
    is_card = data.type == "card"
    account = Account(
        user_id=user_id,
        name=data.name,
        type=data.type,
        currency=data.currency,
        initial_balance=(
            ZERO if data.type in _NO_INITIAL_BALANCE_TYPES else _to_decimal(data.initial_balance)
        ),
        interest_rate=_to_decimal_opt(data.interest_rate),
        interest_rate_promo=_to_decimal_opt(data.interest_rate_promo),
        promo_until=data.promo_until,
        interest_rate_conditional=_to_decimal_opt(data.interest_rate_conditional),
        condition_account_id=data.condition_account_id,
        interest_payout=data.interest_payout,
        condition_type=data.condition_type,
        condition_amount=_to_decimal_opt(data.condition_amount),
        credit_limit=(
            _to_decimal_opt(data.credit_limit) if is_split or is_credit or is_loan else None
        ),
        payment_account_id=(data.payment_account_id if is_split or is_credit or is_loan else None),
        funding_account_id=data.funding_account_id if is_card else None,
        funding_enabled=bool(data.funding_enabled) if is_card else False,
        funding_limit=_to_decimal_opt(data.funding_limit) if is_card else None,
        statement_day=cc.STATEMENT_DAY if is_credit else None,
        payment_day=cc.PAYMENT_DAY if is_credit else None,
        grace_period_days=(
            (data.grace_period_days or cc.DEFAULT_GRACE_DAYS) if is_credit else None
        ),
        transfer_limit=_to_decimal_opt(data.transfer_limit) if is_credit else None,
        term_months=data.term_months if is_loan else None,
        payment_type=data.payment_type if is_loan else None,
        first_payment_date=data.first_payment_date if is_loan else None,
    )
    db.add(account)
    db.flush()
    if is_loan:
        # Выдача кредита (income на счёт-источник) + график платежей
        from app.modules.accounting import credit as credit_module

        credit_module.create_loan(db, account)
    db.commit()
    db.refresh(account)
    credit_stats = _credit_card_stats(db, user_id).get(account.id)
    loan_stats = _credit_accounts_stats(db, user_id).get(account.id)
    return _account_out(
        account,
        _account_balance(account, ZERO),
        credit_stats=credit_stats,
        loan_stats=loan_stats,
    )


# Nullable-поля процентов: явный null в PATCH очищает значение.
_NULLABLE_INTEREST_FIELDS = (
    "interest_rate",
    "interest_rate_promo",
    "promo_until",
    "interest_rate_conditional",
    "condition_account_id",
    "condition_type",
    "condition_amount",
)
_DECIMAL_INTEREST_FIELDS = (
    "interest_rate",
    "interest_rate_promo",
    "interest_rate_conditional",
    "condition_amount",
)


def update_account(
    db: Session, user_id: int, account_id: int, data: schemas.AccountUpdate
) -> schemas.AccountOut:
    account = _get_account_or_404(db, user_id, account_id)
    original_type = account.type
    payload = data.model_dump(exclude_unset=True)
    for field in ("name", "type", "currency"):
        if field in payload and payload[field] is not None:
            setattr(account, field, payload[field])
    if "is_archived" in payload and payload["is_archived"] is not None:
        account.is_archived = payload["is_archived"]

    # --- сплит / кредитная карта: лимит, счёт для платежей, условия грейса ---
    new_type = payload.get("type") or account.type
    credit_limit = payload["credit_limit"] if "credit_limit" in payload else account.credit_limit
    payment_account_id = (
        payload["payment_account_id"]
        if "payment_account_id" in payload
        else account.payment_account_id
    )
    has_credit_terms = any(payload.get(field) is not None for field in _CREDIT_CARD_TERM_FIELDS)
    if new_type != original_type and original_type == "savings":
        # Накопительный счёт перестал быть источником авто-пополнения карт
        _clear_funding_refs(db, user_id, account.id)
    if new_type != original_type and original_type == "credit":
        # Кредит с графиком платежей нельзя превратить в счёт другого типа
        from app.modules.accounting import credit as credit_module

        if credit_module.has_payments(db, user_id, account.id):
            raise HTTPException(
                status_code=400,
                detail="По счёту «Кредит» есть график платежей — тип счёта менять нельзя",
            )
    if new_type == "split":
        if credit_limit is None:
            raise HTTPException(status_code=400, detail="Для счёта «Сплит» укажите кредитный лимит")
        if has_credit_terms:
            raise HTTPException(
                status_code=400,
                detail="Условия кредитной карты доступны только для типа «Кредитная карта»",
            )
        _validate_payment_account(db, user_id, payment_account_id, self_id=account.id)
        account.credit_limit = _to_decimal(credit_limit)
        account.payment_account_id = payment_account_id
        _reset_credit_card_terms(account)
    elif new_type == "credit_card":
        if credit_limit is None:
            raise HTTPException(
                status_code=400, detail="Для кредитной карты укажите кредитный лимит"
            )
        _validate_credit_card_terms(payload.get("statement_day"), payload.get("payment_day"))
        _validate_payment_account(db, user_id, payment_account_id, self_id=account.id)
        account.credit_limit = _to_decimal(credit_limit)
        account.payment_account_id = payment_account_id
        account.statement_day = cc.STATEMENT_DAY
        account.payment_day = cc.PAYMENT_DAY
        account.grace_period_days = (
            payload.get("grace_period_days") or account.grace_period_days or cc.DEFAULT_GRACE_DAYS
        )
        if "transfer_limit" in payload:
            account.transfer_limit = _to_decimal_opt(payload["transfer_limit"])
    elif new_type == "credit":
        from app.modules.accounting import credit as credit_module

        effective_rate = (
            payload["interest_rate"] if "interest_rate" in payload else account.interest_rate
        )
        effective_term = payload["term_months"] if "term_months" in payload else account.term_months
        effective_payment_type = (
            payload["payment_type"] if "payment_type" in payload else account.payment_type
        )
        effective_first_date = (
            payload["first_payment_date"]
            if "first_payment_date" in payload
            else account.first_payment_date
        )
        if has_credit_terms:
            raise HTTPException(
                status_code=400,
                detail="Условия кредитной карты доступны только для типа «Кредитная карта»",
            )
        _validate_loan_terms(
            db,
            user_id,
            credit_limit=credit_limit,
            interest_rate=effective_rate,
            term_months=effective_term,
            payment_type=effective_payment_type,
            first_payment_date=effective_first_date,
            payment_account_id=payment_account_id,
            self_id=account.id,
        )
        conditions_changed = (
            _to_decimal_opt(credit_limit) != _to_decimal_opt(account.credit_limit)
            or _to_decimal_opt(effective_rate) != _to_decimal_opt(account.interest_rate)
            or effective_term != account.term_months
            or effective_payment_type != account.payment_type
            or effective_first_date != account.first_payment_date
        )
        if conditions_changed and credit_module.has_paid_payments(db, user_id, account.id):
            raise HTTPException(
                status_code=400, detail="Условия кредита нельзя менять после первой оплаты"
            )
        account.credit_limit = _to_decimal(credit_limit)
        account.interest_rate = _to_decimal_opt(effective_rate)
        account.term_months = effective_term
        account.payment_type = effective_payment_type
        account.first_payment_date = effective_first_date
        account.payment_account_id = payment_account_id
        _reset_credit_card_terms(account)
        if conditions_changed:
            # Условия поменялись до первой оплаты — график пересобирается
            credit_module.reschedule(db, account)
    elif new_type == "card":
        if has_credit_terms:
            raise HTTPException(
                status_code=400,
                detail="Условия кредитной карты доступны только для типа «Кредитная карта»",
            )
        if any(payload.get(field) is not None for field in _LOAN_TERM_FIELDS):
            raise HTTPException(
                status_code=400,
                detail="Срок, тип платежей и дата первого платежа доступны "
                "только для счёта «Кредит»",
            )
        account.credit_limit = None
        account.payment_account_id = None
        _reset_credit_card_terms(account)
        _reset_loan_terms(account)
        # --- авто-пополнение карты: источник, флаг и месячный лимит ---
        funding_account_id = (
            payload["funding_account_id"]
            if "funding_account_id" in payload
            else account.funding_account_id
        )
        funding_enabled = (
            bool(payload["funding_enabled"])
            if payload.get("funding_enabled") is not None
            else bool(account.funding_enabled)
        )
        _validate_funding_account(
            db,
            user_id,
            funding_account_id,
            funding_enabled=funding_enabled,
            self_id=account.id,
        )
        account.funding_account_id = funding_account_id
        account.funding_enabled = funding_enabled
        if "funding_limit" in payload:
            account.funding_limit = _to_decimal_opt(payload["funding_limit"])
    else:
        if account.type in ("split", "credit_card", "credit") and credit_limit is not None:
            raise HTTPException(
                status_code=400,
                detail="Кредитный лимит доступен только для счетов «Сплит» и «Кредитная карта»",
            )
        if account.type == "split" and _has_split_purchases(db, user_id, account.id):
            raise HTTPException(
                status_code=400,
                detail="По сплит-счёту есть покупки — сначала закройте их, затем меняйте тип",
            )
        if has_credit_terms:
            raise HTTPException(
                status_code=400,
                detail="Условия кредитной карты доступны только для типа «Кредитная карта»",
            )
        if any(payload.get(field) is not None for field in _LOAN_TERM_FIELDS):
            raise HTTPException(
                status_code=400,
                detail="Срок, тип платежей и дата первого платежа доступны "
                "только для счёта «Кредит»",
            )
        _reject_funding_fields(
            payload.get("funding_account_id"),
            payload.get("funding_enabled"),
            payload.get("funding_limit"),
        )
        account.credit_limit = None
        account.payment_account_id = None
        _reset_credit_card_terms(account)
        _reset_loan_terms(account)
        _reset_funding_fields(account)

    # Кредит и кредитная карта открываются без денег — начальный остаток не используется
    if account.type in _NO_INITIAL_BALANCE_TYPES:
        account.initial_balance = ZERO
    elif "initial_balance" in payload and payload["initial_balance"] is not None:
        account.initial_balance = _to_decimal(payload["initial_balance"])

    if "condition_account_id" in payload:
        _validate_condition_account(
            db, user_id, payload["condition_account_id"], self_id=account.id
        )
    for field in _NULLABLE_INTEREST_FIELDS:
        if field in payload:
            value = payload[field]
            if field in _DECIMAL_INTEREST_FIELDS:
                value = _to_decimal_opt(value)
            setattr(account, field, value)
    if payload.get("interest_payout") is not None:
        account.interest_payout = payload["interest_payout"]

    db.commit()
    db.refresh(account)

    deltas = _account_balances(db, user_id)
    balance = _account_balance(account, deltas.get(account.id, ZERO))
    return _account_out(
        account,
        balance,
        _split_accounts_stats(db, user_id).get(account.id),
        _credit_card_stats(db, user_id).get(account.id),
        _credit_accounts_stats(db, user_id).get(account.id),
        cashback.get_bonus_account(db, user_id, account.id),
    )


def delete_account(db: Session, user_id: int, account_id: int) -> None:
    account = _get_account_or_404(db, user_id, account_id)
    has_transactions = (
        db.query(Transaction.id)
        .filter(
            Transaction.user_id == user_id,
            or_(Transaction.account_id == account_id, Transaction.to_account_id == account_id),
        )
        .first()
        is not None
    )
    if has_transactions:
        raise HTTPException(
            status_code=400,
            detail="Нельзя удалить счёт с операциями — перенесите операции или архивируйте счёт",
        )
    if _has_split_purchases(db, user_id, account_id):
        raise HTTPException(
            status_code=400, detail="Нельзя удалить сплит-счёт с покупками — закройте их"
        )
    from app.modules.accounting import credit as credit_module

    if credit_module.has_payments(db, user_id, account_id):
        raise HTTPException(
            status_code=400,
            detail="Нельзя удалить счёт «Кредит» с графиком платежей — сначала закройте кредит",
        )
    # Страховка для диалектов без FK ON DELETE SET NULL (SQLite в тестах):
    # снимаем ссылки «счёт-условие» у накопительных счетов пользователя.
    db.query(Account).filter(
        Account.user_id == user_id, Account.condition_account_id == account_id
    ).update({Account.condition_account_id: None}, synchronize_session=False)
    # ...и ссылки «счёт для платежей по сплиту».
    db.query(Account).filter(
        Account.user_id == user_id, Account.payment_account_id == account_id
    ).update({Account.payment_account_id: None}, synchronize_session=False)
    # ...и ссылки «счёт-источник авто-пополнения карты».
    _clear_funding_refs(db, user_id, account_id)
    db.delete(account)
    db.commit()


def _credit_card_statement_out(info: cc.StatementInfo) -> schemas.CreditCardStatementOut:
    """Выписка кредитной карты → схема ответа."""
    return schemas.CreditCardStatementOut(
        statement_date=info.statement_date,
        payment_due_date=info.payment_due_date,
        charged=info.charged,
        repaid=info.repaid,
        repaid_on_time=info.repaid_on_time,
        outstanding=info.outstanding,
        status=info.status,
    )


def get_credit_card_detail(
    db: Session, user_id: int, account_id: int, today: Optional[date] = None
) -> schemas.CreditCardDetailOut:
    """Детали кредитной карты: расчётный месяц, выписки, траты с грейсом, платежи.

    Дата расчёта фиксируется аргументом ``today`` (для тестов), по умолчанию —
    текущая дата (naive UTC).
    """
    day = today or _today()
    account = _get_account_or_404(db, user_id, account_id)
    if account.type != "credit_card":
        raise HTTPException(status_code=400, detail="Счёт не является кредитной картой")

    stats = _credit_card_stats(db, user_id, day).get(account.id, {})
    snapshot = stats.get("snapshot") or cc.credit_snapshot([], [], day)
    entries = stats.get("entries") or {
        "charges": [],
        "repayments": [],
        "transfers": [],
        "operations": [],
    }
    status_by_statement = {item.statement_date: item.status for item in snapshot.statements}

    period_start, period_end = cc.period_bounds(day)
    charges: list[schemas.CreditCardChargeOut] = []
    for charge in entries["charges"]:
        occurred_on = charge["occurred_at"].date()
        statement_date = cc.statement_for_operation(occurred_on)
        charges.append(
            schemas.CreditCardChargeOut(
                id=charge["id"],
                kind=charge["kind"],
                amount=charge["amount"],
                occurred_at=charge["occurred_at"],
                comment=charge["comment"],
                category_id=charge["category_id"],
                category_name=charge["category_name"],
                to_account_id=charge["to_account_id"],
                to_account_name=charge["to_account_name"],
                statement_date=statement_date,
                payment_due_date=cc.payment_due_date(statement_date),
                grace_days=cc.grace_days(occurred_on),
                status=status_by_statement.get(statement_date, cc.PENDING),
                in_current_period=period_start <= occurred_on <= period_end,
            )
        )

    deltas = _account_balances(db, user_id)
    balance = _account_balance(account, deltas.get(account.id, ZERO))
    return schemas.CreditCardDetailOut(
        account=_account_out(
            account,
            balance,
            credit_stats=stats or None,
            bonus_account=cashback.get_bonus_account(db, user_id, account.id),
        ),
        period_start=period_start,
        period_end=period_end,
        next_statement_date=cc.next_statement_date(day),
        statements=[_credit_card_statement_out(item) for item in snapshot.statements],
        charges=charges,
        upcoming_payments=[
            _credit_card_statement_out(item)
            for item in snapshot.statements
            if item.outstanding > ZERO and item.payment_due_date >= day
        ],
        operations=[schemas.TransactionOut.model_validate(tx) for tx in entries["operations"]],
    )


# ============================================================
# КАТЕГОРИИ
# ============================================================


def _get_category_or_404(db: Session, user_id: int, category_id: int) -> Category:
    category = (
        db.query(Category).filter(Category.id == category_id, Category.user_id == user_id).first()
    )
    if category is None:
        raise HTTPException(status_code=404, detail="Категория не найдена")
    return category


def _validate_parent(
    db: Session, user_id: int, parent_id: Optional[int], kind: str, self_id: Optional[int] = None
) -> None:
    if parent_id is None:
        return
    if self_id is not None and parent_id == self_id:
        raise HTTPException(status_code=400, detail="Категория не может быть родителем самой себе")
    parent = _get_category_or_404(db, user_id, parent_id)
    if parent.kind != kind:
        raise HTTPException(
            status_code=400,
            detail="Родительская категория должна иметь тот же тип (доход/расход)",
        )


def list_categories(
    db: Session,
    user_id: int,
    kind: Optional[str] = None,
    include_archived: bool = False,
) -> list[schemas.CategoryOut]:
    ensure_defaults(db, user_id)
    ensure_interest_category(db, user_id)
    query = db.query(Category).filter(Category.user_id == user_id)
    if kind is not None:
        query = query.filter(Category.kind == kind)
    if not include_archived:
        query = query.filter(Category.is_archived.is_(False))
    categories = query.order_by(Category.kind.asc(), Category.name.asc()).all()
    return [schemas.CategoryOut.model_validate(c) for c in categories]


def create_category(db: Session, user_id: int, data: schemas.CategoryCreate) -> schemas.CategoryOut:
    _validate_parent(db, user_id, data.parent_id, data.kind)
    category = Category(
        user_id=user_id,
        name=data.name,
        kind=data.kind,
        parent_id=data.parent_id,
        icon=data.icon,
        color=data.color,
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return schemas.CategoryOut.model_validate(category)


def update_category(
    db: Session, user_id: int, category_id: int, data: schemas.CategoryUpdate
) -> schemas.CategoryOut:
    category = _get_category_or_404(db, user_id, category_id)
    payload = data.model_dump(exclude_unset=True)

    if "parent_id" in payload:
        parent_id = payload["parent_id"]
        if parent_id is not None:
            _validate_parent(db, user_id, parent_id, category.kind, self_id=category.id)
        category.parent_id = parent_id

    if "is_archived" in payload and payload["is_archived"] is True and category.is_system:
        raise HTTPException(
            status_code=400,
            detail="Системную категорию нельзя архивировать — по ней начисляются проценты",
        )

    for field in ("name", "icon", "color"):
        if field in payload and payload[field] is not None:
            setattr(category, field, payload[field])
    if "is_archived" in payload and payload["is_archived"] is not None:
        category.is_archived = payload["is_archived"]

    db.commit()
    db.refresh(category)
    return schemas.CategoryOut.model_validate(category)


def delete_category(db: Session, user_id: int, category_id: int) -> None:
    category = _get_category_or_404(db, user_id, category_id)
    if category.is_system:
        raise HTTPException(
            status_code=400,
            detail="Системную категорию нельзя удалить — по ней начисляются проценты",
        )
    has_transactions = (
        db.query(Transaction.id)
        .filter(Transaction.user_id == user_id, Transaction.category_id == category_id)
        .first()
        is not None
    )
    if has_transactions:
        raise HTTPException(
            status_code=400,
            detail="Нельзя удалить категорию с операциями — архивируйте её",
        )
    has_children = (
        db.query(Category.id)
        .filter(Category.user_id == user_id, Category.parent_id == category_id)
        .first()
        is not None
    )
    if has_children:
        raise HTTPException(
            status_code=400, detail="Нельзя удалить категорию, у которой есть подкатегории"
        )
    db.delete(category)
    db.commit()


# ============================================================
# ОПЕРАЦИИ
# ============================================================


def _get_transaction_or_404(db: Session, user_id: int, transaction_id: int) -> Transaction:
    transaction = (
        db.query(Transaction)
        .filter(Transaction.id == transaction_id, Transaction.user_id == user_id)
        .first()
    )
    if transaction is None:
        raise HTTPException(status_code=404, detail="Операция не найдена")
    return transaction


def _validate_transaction_refs(
    db: Session, user_id: int, account_id: int, category_id: int
) -> tuple[Account, Category]:
    account = _get_account_or_404(db, user_id, account_id)
    if account.is_archived:
        raise HTTPException(status_code=400, detail="Счёт в архиве — выберите другой счёт")
    if account.type == "split":
        raise HTTPException(
            status_code=400,
            detail="Операции по сплит-счёту создаются только через покупки в сплит",
        )
    if account.type == "credit":
        raise HTTPException(
            status_code=400,
            detail="Операции по счёту «Кредит» создаются через раздел «Кредит»",
        )
    category = _get_category_or_404(db, user_id, category_id)
    if category.is_archived:
        raise HTTPException(status_code=400, detail="Категория в архиве — выберите другую")
    return account, category


# Операции, созданные сплитом: правятся/удаляются только через раздел «Сплит».
SPLIT_LOCKED_SOURCES = ("split_purchase", "split_payment")
# Операции, созданные кредитом: правятся/удаляются только через раздел «Кредит».
CREDIT_LOCKED_SOURCES = ("credit_disbursement", "credit_payment", "credit_interest")
# Операции бонусов: списание баллов и реверсивный кэшбэк — только через раздел «Кэшбэк».
BONUS_LOCKED_SOURCES = ("bonus_spend", "bonus_redemption")


def _ensure_not_locked(transaction: Transaction) -> None:
    """Запрещает ручную правку/удаление операций сплита, кредита и бонусов."""
    if transaction.source in SPLIT_LOCKED_SOURCES:
        raise HTTPException(
            status_code=400,
            detail="Операция создана сплитом — измените её через платежи по сплиту",
        )
    if transaction.source in CREDIT_LOCKED_SOURCES:
        raise HTTPException(
            status_code=400,
            detail="Операция создана кредитом — измените её через раздел «Кредит»",
        )
    if transaction.source in BONUS_LOCKED_SOURCES:
        raise HTTPException(
            status_code=400,
            detail="Операция создана бонусной программой — измените её через раздел «Кэшбэк»",
        )


def _ensure_not_reversed(db: Session, user_id: int, transaction: Transaction, action: str) -> None:
    """Запрещает изменить/удалить покупку, по которой уже выведен реверсивный кэшбэк."""
    has_redemption = (
        db.query(BonusTransaction.id)
        .filter(
            BonusTransaction.user_id == user_id,
            BonusTransaction.transaction_id == transaction.id,
            BonusTransaction.type == cashback.REDEMPTION,
            BonusTransaction.source == cashback.REVERSE_SOURCE,
        )
        .first()
        is not None
    )
    if has_redemption:
        raise HTTPException(
            status_code=400,
            detail=f"Нельзя {action} покупку: по ней уже выведен реверсивный кэшбэк",
        )


def _ensure_not_split_locked(transaction: Transaction) -> None:
    """Прежнее имя проверки блокировок операций (сплит + кредит + бонусы)."""
    _ensure_not_locked(transaction)


def _validate_transfer_refs(
    db: Session, user_id: int, from_account_id: int, to_account_id: int
) -> tuple[Account, Account]:
    """Проверяет счета перевода: разные, существуют, не в архиве, не сплит."""
    if from_account_id == to_account_id:
        raise HTTPException(
            status_code=400, detail="Счёт-источник и счёт-получатель должны различаться"
        )
    from_account = _get_account_or_404(db, user_id, from_account_id)
    to_account = _get_account_or_404(db, user_id, to_account_id)
    if from_account.is_archived:
        raise HTTPException(status_code=400, detail="Счёт-источник в архиве — выберите другой счёт")
    if to_account.is_archived:
        raise HTTPException(
            status_code=400, detail="Счёт-получатель в архиве — выберите другой счёт"
        )
    if "split" in (from_account.type, to_account.type):
        raise HTTPException(
            status_code=400,
            detail="Платежи по сплиту оформляются через раздел «Сплит», а не переводом",
        )
    if "credit" in (from_account.type, to_account.type):
        raise HTTPException(
            status_code=400,
            detail="Погашение кредита оформляется через раздел «Кредит», а не переводом",
        )
    return from_account, to_account


# Выдача кредита — не доход пользователя: операции с этим ``source`` исключаем из отчётов.
LOAN_DISBURSEMENT_SOURCE = "credit_disbursement"
# Реверсивный кэшбэк — возврат части расходов: в отчётах доходом не считается,
# но это реальные деньги на счёте, поэтому баланс счёта он увеличивает.
BONUS_REDEMPTION_SOURCE = "bonus_redemption"

# Источники, не являющиеся доходом/расходом пользователя в суммах и отчётах.
NON_INCOME_SOURCES = (LOAN_DISBURSEMENT_SOURCE, BONUS_REDEMPTION_SOURCE)
# Авто-пополнение карты — перевод между своими счетами: в доходы/расходы не
# входит по ``kind='transfer'``, но меняет балансы обоих счетов.
AUTO_TOPUP_SOURCE = "auto_topup"
# Источники, не меняющие реальный баланс счёта (выдача кредита ушла в банк).
NON_BALANCE_SOURCES = (LOAN_DISBURSEMENT_SOURCE,)


def _without_sources(sources: tuple[str, ...]):
    """Условие «``source`` не входит в перечень» (NULL-safe по ``source``)."""
    return or_(
        Transaction.source.is_(None),
        Transaction.source.notin_(sources),
    )


def _without_non_income_sources():
    """Условие «операция учитывается в суммах и отчётах как доход/расход»."""
    return _without_sources(NON_INCOME_SOURCES)


def _without_non_balance_sources():
    """Условие «операция меняет реальный баланс счёта»."""
    return _without_sources(NON_BALANCE_SOURCES)


def _transactions_filters(
    user_id: int,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    kind: Optional[str] = None,
    category_id: Optional[int] = None,
    account_id: Optional[int] = None,
    q: Optional[str] = None,
    source: Optional[str] = None,
):
    start, end = _date_range_bounds(date_from, date_to)
    conditions = [Transaction.user_id == user_id]
    if start is not None:
        conditions.append(Transaction.occurred_at >= start)
    if end is not None:
        conditions.append(Transaction.occurred_at < end)
    if kind is not None:
        conditions.append(Transaction.kind == kind)
    if category_id is not None:
        conditions.append(Transaction.category_id == category_id)
    if account_id is not None:
        # Для перевода счёт может быть как источником (account_id), так и получателем
        conditions.append(
            or_(Transaction.account_id == account_id, Transaction.to_account_id == account_id)
        )
    if source is not None:
        conditions.append(Transaction.source == source)
    if q:
        conditions.append(Transaction.comment.ilike(f"%{q}%"))
    return conditions


def list_transactions(
    db: Session,
    user_id: int,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    kind: Optional[str] = None,
    category_id: Optional[int] = None,
    account_id: Optional[int] = None,
    q: Optional[str] = None,
    source: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> schemas.TransactionListOut:
    ensure_defaults(db, user_id)
    conditions = _transactions_filters(
        user_id, date_from, date_to, kind, category_id, account_id, q, source
    )

    total = db.query(func.count(Transaction.id)).filter(*conditions).scalar() or 0

    # Выдача кредита и реверсивный кэшбэк — не доход: в суммы (sum_income и т.д.)
    # они не попадают, но сами операции остаются в списке ниже.
    sums = (
        db.query(Transaction.kind, func.coalesce(func.sum(Transaction.amount), 0))
        .filter(*conditions, _without_non_income_sources())
        .group_by(Transaction.kind)
        .all()
    )
    sum_income = ZERO
    sum_expense = ZERO
    sum_transfer = ZERO
    for k, total_amount in sums:
        if k == "income":
            sum_income = _quantize(_to_decimal(total_amount))
        elif k == "expense":
            sum_expense = _quantize(_to_decimal(total_amount))
        else:
            sum_transfer = _quantize(_to_decimal(total_amount))

    transactions = (
        db.query(Transaction)
        .filter(*conditions)
        .order_by(Transaction.occurred_at.desc(), Transaction.id.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )

    return schemas.TransactionListOut(
        items=[schemas.TransactionOut.model_validate(t) for t in transactions],
        total=int(total),
        limit=limit,
        offset=offset,
        sum_income=sum_income,
        sum_expense=sum_expense,
        sum_transfer=sum_transfer,
    )


# Поля операции, изменение которых влияет на начисление кэшбэка.
_BONUS_ACCRUAL_FIELDS = ("amount", "category_id", "account_id", "mcc", "occurred_at")


def _month_bounds(moment: datetime) -> tuple[datetime, datetime]:
    """Границы календарного месяца ``moment``: ``[начало, начало следующего)``."""
    start = datetime(moment.year, moment.month, 1)
    if moment.month == 12:
        return start, datetime(moment.year + 1, 1, 1)
    return start, datetime(moment.year, moment.month + 1, 1)


def _auto_topup_spent(db: Session, user_id: int, card_id: int, occurred_at: datetime) -> Decimal:
    """Сумма авто-пополнений карты за календарный месяц ``occurred_at``."""
    start, end = _month_bounds(occurred_at)
    total = (
        db.query(func.coalesce(func.sum(Transaction.amount), 0))
        .filter(
            Transaction.user_id == user_id,
            Transaction.kind == "transfer",
            Transaction.source == AUTO_TOPUP_SOURCE,
            Transaction.to_account_id == card_id,
            Transaction.occurred_at >= start,
            Transaction.occurred_at < end,
        )
        .scalar()
    )
    return _quantize(_to_decimal(total))


def _auto_topup(
    db: Session,
    user_id: int,
    card: Account,
    amount: Decimal,
    occurred_at: datetime,
) -> Optional[Decimal]:
    """Авто-пополнение карты при нехватке средств на списание ``amount``.

    Недостающая до нуля сумма переводится со счёта-источника
    (``funding_account_id``) одной строкой ``kind='transfer'`` с
    ``source='auto_topup'`` и ``is_system=True``. Вызывается до создания
    основной операции, чтобы баланс карты ещё не учитывал списание, и без
    собственного ``commit`` — пополнение и операция сохраняются атомарно.

    Возвращает сумму пополнения или ``None``, если оно не потребовалось.
    """
    if card.type != "card" or not card.funding_enabled or card.funding_account_id is None:
        return None
    deltas = _account_balances(db, user_id)
    balance = _account_balance(card, deltas.get(card.id, ZERO))
    if balance >= amount:
        return None
    need = _quantize(amount - balance)
    source = (
        db.query(Account)
        .filter(Account.id == card.funding_account_id, Account.user_id == user_id)
        .first()
    )
    if source is None:
        raise HTTPException(
            status_code=400,
            detail="Счёт-источник авто-пополнения не найден — выберите другой счёт",
        )
    if source.is_archived:
        raise HTTPException(
            status_code=400,
            detail="Счёт-источник авто-пополнения в архиве — выберите другой счёт",
        )
    limit = _to_decimal_opt(card.funding_limit)
    if limit is not None:
        spent = _auto_topup_spent(db, user_id, card.id, occurred_at)
        if spent + need > limit:
            left = max(limit - spent, ZERO)
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Превышен лимит авто-пополнения за месяц: нужно {need} ₽, "
                    f"осталось {_quantize(left)} ₽ из {_quantize(limit)} ₽"
                ),
            )
    source_balance = _account_balance(source, deltas.get(source.id, ZERO))
    if source_balance < need:
        raise HTTPException(
            status_code=400, detail="Недостаточно средств на карте и на счёте-источнике"
        )
    db.add(
        Transaction(
            user_id=user_id,
            account_id=source.id,
            to_account_id=card.id,
            category_id=None,
            kind="transfer",
            amount=need,
            occurred_at=occurred_at,
            comment=f"Авто-пополнение с «{source.name}»",
            source=AUTO_TOPUP_SOURCE,
            is_system=True,
            transfer_group_id=str(uuid4()),
        )
    )
    db.flush()
    return need


def create_transaction(
    db: Session, user_id: int, data: schemas.TransactionCreate
) -> schemas.TransactionOut:
    account, category = _validate_transaction_refs(db, user_id, data.account_id, data.category_id)
    amount = _to_decimal(data.amount)
    occurred_at = _normalize_dt(data.occurred_at)
    # Нехватка средств на карте при расходе → авто-пополнение с накопительного счёта
    if category.kind == "expense":
        _auto_topup(db, user_id, account, amount, occurred_at)
    transaction = Transaction(
        user_id=user_id,
        account_id=data.account_id,
        category_id=data.category_id,
        kind=category.kind,
        amount=amount,
        occurred_at=occurred_at,
        comment=data.comment,
        source="manual",
        is_system=False,
        mcc=data.mcc,
    )
    db.add(transaction)
    db.flush()
    # Кэшбэк: если к счёту привязана бонусная программа — начисляем баллы
    cashback.accrue_for_transaction(db, user_id, transaction)
    db.commit()
    db.refresh(transaction)
    return schemas.TransactionOut.model_validate(transaction)


def create_transfer(
    db: Session, user_id: int, data: schemas.TransferCreate
) -> schemas.TransactionOut:
    """Перевод между счетами: одна строка ``kind='transfer'``."""
    from_account, to_account = _validate_transfer_refs(
        db, user_id, data.from_account_id, data.to_account_id
    )
    amount = _to_decimal(data.amount)
    occurred_at = _normalize_dt(data.occurred_at)
    # Перевод с карты при нехватке средств → авто-пополнение с накопительного счёта
    _auto_topup(db, user_id, from_account, amount, occurred_at)
    transaction = Transaction(
        user_id=user_id,
        account_id=from_account.id,
        to_account_id=to_account.id,
        category_id=None,
        kind="transfer",
        amount=amount,
        occurred_at=occurred_at,
        comment=data.comment,
        source="manual",
        is_system=False,
        transfer_group_id=str(uuid4()),
    )
    db.add(transaction)
    db.commit()
    db.refresh(transaction)
    return schemas.TransactionOut.model_validate(transaction)


def get_transaction(db: Session, user_id: int, transaction_id: int) -> schemas.TransactionOut:
    transaction = _get_transaction_or_404(db, user_id, transaction_id)
    return schemas.TransactionOut.model_validate(transaction)


def update_transaction(
    db: Session, user_id: int, transaction_id: int, data: schemas.TransactionUpdate
) -> schemas.TransactionOut:
    transaction = _get_transaction_or_404(db, user_id, transaction_id)
    _ensure_not_locked(transaction)
    _ensure_not_reversed(db, user_id, transaction, "изменить")
    payload = data.model_dump(exclude_unset=True)

    if transaction.kind == "transfer":
        if payload.get("category_id") is not None:
            raise HTTPException(status_code=400, detail="У перевода не может быть категории")
        from_id = payload.get("account_id") or transaction.account_id
        to_id = payload.get("to_account_id") or transaction.to_account_id
        if payload.get("account_id") is not None or payload.get("to_account_id") is not None:
            _validate_transfer_refs(db, user_id, from_id, to_id)
            transaction.account_id = from_id
            transaction.to_account_id = to_id
        if payload.get("amount") is not None:
            transaction.amount = _to_decimal(payload["amount"])
        if payload.get("occurred_at") is not None:
            transaction.occurred_at = _normalize_dt(payload["occurred_at"])
        if "comment" in payload:
            transaction.comment = payload["comment"]
        db.commit()
        db.refresh(transaction)
        return schemas.TransactionOut.model_validate(transaction)

    if payload.get("to_account_id") is not None:
        raise HTTPException(
            status_code=400, detail="Счёт-получатель указывается только для перевода"
        )

    account_id = payload.get("account_id") or transaction.account_id
    category_id = payload.get("category_id") or transaction.category_id

    # Перепроверяем ссылки и синхронизируем kind при смене категории/счёта
    refs_changed = payload.get("account_id") is not None or payload.get("category_id") is not None
    if refs_changed:
        _, category = _validate_transaction_refs(db, user_id, account_id, category_id)
        transaction.account_id = account_id
        transaction.category_id = category_id
        transaction.kind = category.kind

    if payload.get("amount") is not None:
        transaction.amount = _to_decimal(payload["amount"])
    if payload.get("occurred_at") is not None:
        transaction.occurred_at = _normalize_dt(payload["occurred_at"])
    if "comment" in payload:
        transaction.comment = payload["comment"]
    if "mcc" in payload:
        transaction.mcc = payload["mcc"]

    # Изменились поля, влияющие на кэшбэк — пересчитываем начисление баллов
    if any(field in payload for field in _BONUS_ACCRUAL_FIELDS):
        cashback.accrue_for_transaction(db, user_id, transaction)

    source = transaction.source
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if source == "interest":
            # Уникальный индекс «одно начисление % на счёт в день»: не даём
            # перенести начисление на день/счёт, где оно уже есть.
            raise HTTPException(
                status_code=409,
                detail="Начисление процентов за этот день по счёту уже существует",
            ) from exc
        raise
    db.refresh(transaction)
    return schemas.TransactionOut.model_validate(transaction)


def delete_transaction(db: Session, user_id: int, transaction_id: int) -> None:
    transaction = _get_transaction_or_404(db, user_id, transaction_id)
    _ensure_not_locked(transaction)
    _ensure_not_reversed(db, user_id, transaction, "удалить")
    # Снимаем начисленный за операцию кэшбэк (баллы возвращаются на баланс)
    cashback.remove_accrual(db, transaction.id, user_id)
    db.delete(transaction)
    db.commit()


# ============================================================
# ОТЧЁТЫ
# ============================================================


def report_summary(
    db: Session, user_id: int, date_from: Optional[date] = None, date_to: Optional[date] = None
) -> schemas.ReportSummaryOut:
    conditions = _transactions_filters(user_id, date_from, date_to)
    # Переводы не являются доходом или расходом — в сводку не попадают
    conditions.append(Transaction.kind != "transfer")
    # Выдача кредита и реверсивный кэшбэк — не доход: в сводку не попадают
    conditions.append(_without_non_income_sources())
    rows = (
        db.query(
            Transaction.kind,
            func.coalesce(func.sum(Transaction.amount), 0),
            func.count(Transaction.id),
        )
        .filter(*conditions)
        .group_by(Transaction.kind)
        .all()
    )
    income = ZERO
    expense = ZERO
    count = 0
    for kind, total_amount, cnt in rows:
        if kind == "income":
            income = _quantize(_to_decimal(total_amount))
        else:
            expense = _quantize(_to_decimal(total_amount))
        count += int(cnt or 0)
    return schemas.ReportSummaryOut(
        income=income,
        expense=expense,
        balance=_quantize(income - expense),
        transactions_count=count,
    )


def _user_category_index(
    db: Session, user_id: int
) -> tuple[dict[int, Optional[int]], dict[int, str]]:
    """Индекс категорий пользователя (включая архивные): parent_id и имя по id."""
    rows = (
        db.query(Category.id, Category.name, Category.parent_id)
        .filter(Category.user_id == user_id)
        .all()
    )
    parents: dict[int, Optional[int]] = {}
    names: dict[int, str] = {}
    for category_id, name, parent_id in rows:
        cid = int(category_id)
        names[cid] = name
        parents[cid] = int(parent_id) if parent_id is not None else None
    return parents, names


def _subtree_category_ids(parents: dict[int, Optional[int]], root_id: int) -> set[int]:
    """``root_id`` и все его потомки (обход в ширину, защита от циклов)."""
    children: dict[int, list[int]] = {}
    for category_id, parent_id in parents.items():
        if parent_id is not None:
            children.setdefault(parent_id, []).append(category_id)
    result = {root_id}
    stack = [root_id]
    while stack:
        current = stack.pop()
        for child_id in children.get(current, []):
            if child_id not in result:
                result.add(child_id)
                stack.append(child_id)
    return result


def _scope_root(parents: dict[int, Optional[int]], scope: set[int], category_id: int) -> int:
    """Корень ``category_id`` внутри ``scope`` (подъём по parent_id, защита от циклов)."""
    current = category_id
    visited = {current}
    while True:
        parent_id = parents.get(current)
        if parent_id is None or parent_id not in scope or parent_id in visited:
            return current
        visited.add(parent_id)
        current = parent_id


def report_by_category(
    db: Session,
    user_id: int,
    kind: str,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    level: str = "all",
    root_id: Optional[int] = None,
    include_children: bool = True,
) -> schemas.CategoryReportOut:
    """Отчёт по категориям за период.

    ``level``:
      * ``all`` — плоско: суммы операций по каждой категории;
      * ``parent`` — суммы по поддереву, свёрнутые в корневые категории
        (сумма родителя = свои операции + операции всех потомков).

    ``root_id`` — ограничить отчёт поддеревом категории (она сама и её потомки).
    ``include_children=False`` — исключить потомков из выборки: вместе с ``root_id``
    остаётся только сама категория, без него — только корневые категории.
    """
    parents, names = _user_category_index(db, user_id)
    if root_id is not None:
        root = _get_category_or_404(db, user_id, root_id)
        scope = _subtree_category_ids(parents, root.id)
        if not include_children:
            scope = {int(root.id)}
    else:
        scope = set(parents)
        if not include_children:
            # Только корневые категории: без родителя или с «потерянным» родителем.
            scope = {
                category_id
                for category_id, parent_id in parents.items()
                if parent_id is None or parent_id not in parents
            }

    conditions = _transactions_filters(user_id, date_from, date_to, kind=kind)
    rows = (
        db.query(
            Transaction.category_id,
            func.coalesce(func.sum(Transaction.amount), 0),
        )
        .join(Category, Transaction.category_id == Category.id)
        .filter(*conditions, Transaction.kind != "transfer", _without_non_income_sources())
        .group_by(Transaction.category_id)
        .all()
    )
    own_sums = {
        int(category_id): _quantize(_to_decimal(total))
        for category_id, total in rows
        if int(category_id) in scope
    }

    sums: dict[int, Decimal] = {}
    if level == "parent":
        for category_id, amount in own_sums.items():
            bucket = _scope_root(parents, scope, category_id)
            sums[bucket] = sums.get(bucket, ZERO) + amount
    else:
        sums = own_sums

    raw = [
        (category_id, names.get(category_id, ""), amount) for category_id, amount in sums.items()
    ]
    raw.sort(key=lambda item: item[2], reverse=True)
    total = ZERO
    for _, _, amount in raw:
        total += amount

    items = []
    for category_id, name, amount in raw:
        if total > 0:
            share = float((amount / total * 100).quantize(Decimal("0.01")))
        else:
            share = 0.0
        items.append(
            schemas.CategoryReportItem(
                category_id=category_id, name=name, amount=amount, share=share
            )
        )
    return schemas.CategoryReportOut(kind=kind, total=_quantize(total), items=items)


def report_monthly(db: Session, user_id: int, year: int) -> schemas.MonthlyReportOut:
    start = datetime(year, 1, 1)
    end = datetime(year + 1, 1, 1)
    rows = (
        db.query(Transaction.kind, Transaction.amount, Transaction.occurred_at)
        .filter(
            Transaction.user_id == user_id,
            Transaction.occurred_at >= start,
            Transaction.occurred_at < end,
            Transaction.kind != "transfer",
            _without_non_income_sources(),
        )
        .all()
    )
    income = [ZERO] * 12
    expense = [ZERO] * 12
    for kind, amount, occurred_at in rows:
        month_index = occurred_at.month - 1
        value = _to_decimal(amount)
        if kind == "income":
            income[month_index] += value
        else:
            expense[month_index] += value

    months = []
    for i in range(12):
        inc = _quantize(income[i])
        exp = _quantize(expense[i])
        months.append(
            schemas.MonthlyPoint(
                month=i + 1,
                label=MONTH_SHORT[i],
                income=inc,
                expense=exp,
                balance=_quantize(inc - exp),
            )
        )
    return schemas.MonthlyReportOut(year=year, months=months)


def report_daily(
    db: Session,
    user_id: int,
    kind: str = "expense",
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
) -> schemas.DailyReportOut:
    """Суммы по дням за период (для графика «Расходы по дням» на дашборде)."""
    conditions = _transactions_filters(user_id, date_from, date_to, kind=kind)
    day = func.date(Transaction.occurred_at)

    rows = (
        db.query(day, func.coalesce(func.sum(Transaction.amount), 0))
        .filter(*conditions, Transaction.kind != "transfer", _without_non_income_sources())
        .group_by(day)
        .order_by(day.asc())
        .all()
    )

    items = []
    total = ZERO
    for day_value, day_total in rows:
        # SQLite возвращает строку "YYYY-MM-DD", PostgreSQL — datetime.date.
        day_str = day_value if isinstance(day_value, str) else day_value.isoformat()
        amount = _quantize(_to_decimal(day_total))
        total += amount
        items.append(schemas.DailyPoint(date=day_str, amount=amount))

    return schemas.DailyReportOut(kind=kind, total=_quantize(total), items=items)
