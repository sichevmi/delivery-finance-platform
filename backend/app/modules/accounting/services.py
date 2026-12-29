"""Бизнес-логика подсистемы «Домашняя бухгалтерия».

Модуль изолирован от deliveries/analytics: использует только ``get_db`` и
модели собственного пакета. Все запросы фильтруются по ``user_id``.
"""

import logging
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Optional
from uuid import uuid4

from app.modules.accounting import schemas
from app.modules.accounting.models import (
    Account,
    Category,
    SplitPayment,
    SplitPurchase,
    Transaction,
)
from fastapi import HTTPException
from sqlalchemy import func, or_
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
    existing = db.query(Category).filter(Category.user_id == user_id).first()
    if existing is not None:
        return

    for name, icon, color in DEFAULT_INCOME_CATEGORIES:
        db.add(Category(user_id=user_id, name=name, kind="income", icon=icon, color=color))
    for name, icon, color in DEFAULT_EXPENSE_CATEGORIES:
        db.add(Category(user_id=user_id, name=name, kind="expense", icon=icon, color=color))
    db.commit()
    ensure_interest_category(db, user_id)
    logger.info("✅ Accounting default categories created for user %s", user_id)


def ensure_interest_category(db: Session, user_id: int, commit: bool = True) -> Category:
    """Возвращает системную категорию «Проценты по вкладу», создавая её при отсутствии.

    Ищем по ``is_system=True AND kind='income'`` (переименование категории
    пользователем не ломает поиск). Если у пользователя уже есть категория
    с таким именем (создана вручную), помечаем её системной и разархивируем.
    """
    category = (
        db.query(Category)
        .filter(
            Category.user_id == user_id,
            Category.kind == "income",
            Category.is_system.is_(True),
        )
        .first()
    )
    if category is None:
        category = (
            db.query(Category)
            .filter(
                Category.user_id == user_id,
                Category.kind == "income",
                Category.name == INTEREST_CATEGORY_NAME,
            )
            .first()
        )
        if category is not None:
            category.is_system = True

    if category is None:
        category = Category(
            user_id=user_id,
            name=INTEREST_CATEGORY_NAME,
            kind="income",
            icon=INTEREST_CATEGORY_ICON,
            color=INTEREST_CATEGORY_COLOR,
            is_system=True,
        )
        db.add(category)
    elif category.is_archived:
        category.is_archived = False

    if commit:
        db.commit()
        db.refresh(category)
    else:
        db.flush()
    return category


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
    """
    rows = (
        db.query(
            Transaction.account_id,
            Transaction.kind,
            func.coalesce(func.sum(Transaction.amount), 0),
        )
        .filter(Transaction.user_id == user_id)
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


def _account_out(
    account: Account, balance: Decimal, split_stats: Optional[dict] = None
) -> schemas.AccountOut:
    is_split = account.type == "split"
    credit_limit = _to_decimal_opt(account.credit_limit)
    debt = available = nearest_date = nearest_amount = None
    if is_split:
        stats = split_stats or {}
        debt = _quantize(_to_decimal(stats.get("debt", ZERO)))
        available = _quantize(credit_limit - debt) if credit_limit is not None else None
        nearest_date = stats.get("nearest_date")
        nearest_amount = stats.get("nearest_amount")
    return schemas.AccountOut(
        id=account.id,
        name=account.name,
        type=account.type,
        currency=account.currency,
        initial_balance=_to_decimal(account.initial_balance),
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
        debt=debt,
        available=available,
        nearest_payment_date=nearest_date,
        nearest_payment_amount=nearest_amount,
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
    """Проверяет счёт-источник платежей по сплиту.

    Требования: существует у пользователя, не в архиве, не сплит-счёт
    и не сам сплит-счёт.
    """
    if payment_account_id is None:
        return
    if self_id is not None and payment_account_id == self_id:
        raise HTTPException(
            status_code=400, detail="Счёт для платежей не может совпадать с самим сплит-счётом"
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


def list_accounts(
    db: Session, user_id: int, include_archived: bool = False
) -> list[schemas.AccountOut]:
    query = db.query(Account).filter(Account.user_id == user_id)
    if not include_archived:
        query = query.filter(Account.is_archived.is_(False))
    accounts = query.order_by(Account.id.asc()).all()
    deltas = _account_balances(db, user_id)
    split_stats = _split_accounts_stats(db, user_id)
    result = []
    for a in accounts:
        balance = _to_decimal(a.initial_balance) + deltas.get(a.id, ZERO)
        result.append(_account_out(a, balance, split_stats.get(a.id)))
    return result


def create_account(db: Session, user_id: int, data: schemas.AccountCreate) -> schemas.AccountOut:
    _validate_condition_account(db, user_id, data.condition_account_id)
    if data.type == "split":
        if data.credit_limit is None:
            raise HTTPException(status_code=400, detail="Для счёта «Сплит» укажите кредитный лимит")
        _validate_payment_account(db, user_id, data.payment_account_id)
    elif data.credit_limit is not None or data.payment_account_id is not None:
        raise HTTPException(
            status_code=400,
            detail="Кредитный лимит и счёт для платежей доступны только для счёта «Сплит»",
        )
    account = Account(
        user_id=user_id,
        name=data.name,
        type=data.type,
        currency=data.currency,
        initial_balance=_to_decimal(data.initial_balance),
        interest_rate=_to_decimal_opt(data.interest_rate),
        interest_rate_promo=_to_decimal_opt(data.interest_rate_promo),
        promo_until=data.promo_until,
        interest_rate_conditional=_to_decimal_opt(data.interest_rate_conditional),
        condition_account_id=data.condition_account_id,
        interest_payout=data.interest_payout,
        condition_type=data.condition_type,
        condition_amount=_to_decimal_opt(data.condition_amount),
        credit_limit=_to_decimal_opt(data.credit_limit) if data.type == "split" else None,
        payment_account_id=data.payment_account_id if data.type == "split" else None,
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return _account_out(account, _to_decimal(account.initial_balance))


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
    payload = data.model_dump(exclude_unset=True)
    for field in ("name", "type", "currency"):
        if field in payload and payload[field] is not None:
            setattr(account, field, payload[field])
    if "initial_balance" in payload and payload["initial_balance"] is not None:
        account.initial_balance = _to_decimal(payload["initial_balance"])
    if "is_archived" in payload and payload["is_archived"] is not None:
        account.is_archived = payload["is_archived"]

    # --- сплит: лимит и счёт для платежей ---
    new_type = payload.get("type") or account.type
    credit_limit = payload["credit_limit"] if "credit_limit" in payload else account.credit_limit
    payment_account_id = (
        payload["payment_account_id"]
        if "payment_account_id" in payload
        else account.payment_account_id
    )
    if new_type == "split":
        if credit_limit is None:
            raise HTTPException(status_code=400, detail="Для счёта «Сплит» укажите кредитный лимит")
        _validate_payment_account(db, user_id, payment_account_id, self_id=account.id)
        account.credit_limit = _to_decimal(credit_limit)
        account.payment_account_id = payment_account_id
    else:
        if account.type == "split" and credit_limit is not None:
            raise HTTPException(
                status_code=400,
                detail="Кредитный лимит доступен только для счёта «Сплит»",
            )
        if account.type == "split" and _has_split_purchases(db, user_id, account.id):
            raise HTTPException(
                status_code=400,
                detail="По сплит-счёту есть покупки — сначала закройте их, затем меняйте тип",
            )
        account.credit_limit = None
        account.payment_account_id = None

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
    balance = _to_decimal(account.initial_balance) + deltas.get(account.id, ZERO)
    return _account_out(account, balance, _split_accounts_stats(db, user_id).get(account.id))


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
    # Страховка для диалектов без FK ON DELETE SET NULL (SQLite в тестах):
    # снимаем ссылки «счёт-условие» у накопительных счетов пользователя.
    db.query(Account).filter(
        Account.user_id == user_id, Account.condition_account_id == account_id
    ).update({Account.condition_account_id: None}, synchronize_session=False)
    # ...и ссылки «счёт для платежей по сплиту».
    db.query(Account).filter(
        Account.user_id == user_id, Account.payment_account_id == account_id
    ).update({Account.payment_account_id: None}, synchronize_session=False)
    db.delete(account)
    db.commit()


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
    category = _get_category_or_404(db, user_id, category_id)
    if category.is_archived:
        raise HTTPException(status_code=400, detail="Категория в архиве — выберите другую")
    return account, category


# Операции, созданные сплитом: правятся/удаляются только через раздел «Сплит».
SPLIT_LOCKED_SOURCES = ("split_purchase", "split_payment")


def _ensure_not_split_locked(transaction: Transaction) -> None:
    if transaction.source in SPLIT_LOCKED_SOURCES:
        raise HTTPException(
            status_code=400,
            detail="Операция создана сплитом — измените её через платежи по сплиту",
        )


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
    return from_account, to_account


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

    sums = (
        db.query(Transaction.kind, func.coalesce(func.sum(Transaction.amount), 0))
        .filter(*conditions)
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


def create_transaction(
    db: Session, user_id: int, data: schemas.TransactionCreate
) -> schemas.TransactionOut:
    _, category = _validate_transaction_refs(db, user_id, data.account_id, data.category_id)
    transaction = Transaction(
        user_id=user_id,
        account_id=data.account_id,
        category_id=data.category_id,
        kind=category.kind,
        amount=_to_decimal(data.amount),
        occurred_at=_normalize_dt(data.occurred_at),
        comment=data.comment,
        source="manual",
        is_system=False,
    )
    db.add(transaction)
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
    transaction = Transaction(
        user_id=user_id,
        account_id=from_account.id,
        to_account_id=to_account.id,
        category_id=None,
        kind="transfer",
        amount=_to_decimal(data.amount),
        occurred_at=_normalize_dt(data.occurred_at),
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
    _ensure_not_split_locked(transaction)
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

    db.commit()
    db.refresh(transaction)
    return schemas.TransactionOut.model_validate(transaction)


def delete_transaction(db: Session, user_id: int, transaction_id: int) -> None:
    transaction = _get_transaction_or_404(db, user_id, transaction_id)
    _ensure_not_split_locked(transaction)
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


def report_by_category(
    db: Session,
    user_id: int,
    kind: str,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
) -> schemas.CategoryReportOut:
    conditions = _transactions_filters(user_id, date_from, date_to, kind=kind)
    rows = (
        db.query(
            Transaction.category_id,
            Category.name,
            func.coalesce(func.sum(Transaction.amount), 0),
        )
        .join(Category, Transaction.category_id == Category.id)
        .filter(*conditions, Transaction.kind != "transfer")
        .group_by(Transaction.category_id, Category.name)
        .all()
    )
    raw = [(category_id, name, _quantize(_to_decimal(total))) for category_id, name, total in rows]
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
        .filter(*conditions, Transaction.kind != "transfer")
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
