"""Бонусы/кэшбэк — сервисный слой (работа с БД).

Чистые правила (категория по MCC, ставка месяца, лимиты) — в ``bonus.py``.
Здесь — чтение/запись ``acc_bonus_*`` и пересчёт начисления баллов при
создании/изменении/удалении операции.

Правила начисления:

* кэшбэк начисляется только по расходным операциям счёта, к которому
  привязана бонусная программа (``acc_bonus_accounts``);
* покупка, оплаченная баллами (``source='bonus_spend'``), кэшбэк не даёт;
* категория и ставка определяются гибридно (``bonus.resolve_category``);
* ставка наследуется вниз по дереву категорий: своя → ставка ближайшего
  предка (``Category.parent_id``) → базовая ставка «Все покупки» месяца
  (``acc_bonus_categories.category_id IS NULL``) → 0% (``bonus.resolve_rate``);
  ставки не суммируются; исключённый MCC — 0% несмотря ни на что;
* лимит начисления — ``monthly_limit`` баллов за календарный месяц:
  начисляется только остаток лимита (частичное начисление);
* при изменении операции начисление пересчитывается (прежние баллы
  возвращаются на баланс), при удалении — отменяется;
* ручная корректировка баланса (``type='adjustment'``, ``source='manual'``,
  знаковое ``points``) — не кэшбэк: месячный лимит на неё не распространяется
  и начислением месяца она не считается (``month_accrued`` — только ``accrual``).
"""

from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from app.modules.accounting import bonus as rules
from app.modules.accounting import schemas
from app.modules.accounting.models import (
    Account,
    BonusAccount,
    BonusCategory,
    BonusExcludedMcc,
    BonusTransaction,
    Category,
    CategoryMcc,
    Transaction,
)
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

ACCRUAL = "accrual"
REDEMPTION = "redemption"
ADJUSTMENT = "adjustment"

# Операции, на которые кэшбэк не начисляется: покупка, оплаченная баллами.
NO_ACCRUAL_SOURCES = ("bonus_spend",)

# Источники операций (``Transaction.source``).
SPEND_SOURCE = "bonus_spend"  # покупка: деньги + баллы
REDEEM_TX_SOURCE = "bonus_redemption"  # вывод кэшбэка деньгами (доход)
# Источники записей истории баллов (``BonusTransaction.source``).
DISCOUNT_SOURCE = "discount"  # списание баллов как скидка
REVERSE_SOURCE = "reverse_cashback"  # вывод кэшбэка деньгами
ADJUST_SOURCE = "manual"  # ручная корректировка баланса

# Типы счетов, к которым можно привязать бонусную программу.
BONUS_ACCOUNT_TYPES = ("card", "credit_card")

# Системная категория дохода для реверсивного кэшбэка.
CASHBACK_INCOME_CATEGORY_NAME = "Кэшбэк"
_CASHBACK_INCOME_ICON = "percent"
_CASHBACK_INCOME_COLOR = "#16a34a"

# Сколько записей истории отдаём в деталях бонусной программы.
HISTORY_LIMIT = 100

ZERO = Decimal("0.00")


def _today() -> date:
    """Текущая дата (UTC)."""
    return datetime.utcnow().date()


def _money(value) -> Decimal:
    """Денежная сумма: два знака после запятой (ROUND_HALF_UP)."""
    if value is None:
        return ZERO
    if not isinstance(value, Decimal):
        value = Decimal(str(value))
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# ============================================================
# ЧТЕНИЕ ДАННЫХ БОНУСНОЙ ПРОГРАММЫ
# ============================================================


def get_bonus_account(db: Session, user_id: int, account_id: int) -> Optional[BonusAccount]:
    """Бонусная программа счёта пользователя (или ``None``)."""
    return (
        db.query(BonusAccount)
        .filter(BonusAccount.user_id == user_id, BonusAccount.account_id == account_id)
        .first()
    )


def bonus_accounts_map(db: Session, user_id: int) -> dict[int, BonusAccount]:
    """Бонусные программы пользователя: ``{account_id: BonusAccount}``."""
    rows = db.query(BonusAccount).filter(BonusAccount.user_id == user_id).all()
    return {row.account_id: row for row in rows}


def month_accrued(db: Session, bonus_account_id: int, day: date) -> int:
    """Сколько баллов уже начислено за календарный месяц дня ``day``."""
    start, end = rules.month_bounds(day)
    total = (
        db.query(func.coalesce(func.sum(BonusTransaction.points), 0))
        .filter(
            BonusTransaction.bonus_account_id == bonus_account_id,
            BonusTransaction.type == ACCRUAL,
            BonusTransaction.date >= start,
            BonusTransaction.date <= end,
        )
        .scalar()
    )
    return int(total or 0)


def _month_rates(
    db: Session, bonus_account_id: int, day: date
) -> tuple[dict[int, Decimal], Optional[Decimal]]:
    """Ставки кэшбэка месяца: ``({category_id: rate}, базовая «Все покупки»)``.

    Строка с ``category_id IS NULL`` — базовая ставка «Все покупки» месяца
    (fallback для категорий без своей ставки); в словарь категорий не входит.
    """
    rows = (
        db.query(BonusCategory)
        .filter(
            BonusCategory.bonus_account_id == bonus_account_id,
            BonusCategory.month == day.month,
            BonusCategory.year == day.year,
        )
        .all()
    )
    rates: dict[int, Decimal] = {}
    base_rate: Optional[Decimal] = None
    for row in rows:
        if row.category_id is None:
            base_rate = row.rate
        else:
            rates[row.category_id] = row.rate
    return rates, base_rate


def _base_rate(db: Session, bonus_account_id: int, month: int, year: int) -> Optional[Decimal]:
    """Базовая ставка «Все покупки» месяца (``category_id IS NULL``) или ``None``."""
    row = (
        db.query(BonusCategory)
        .filter(
            BonusCategory.bonus_account_id == bonus_account_id,
            BonusCategory.category_id.is_(None),
            BonusCategory.month == month,
            BonusCategory.year == year,
        )
        .first()
    )
    return row.rate if row is not None else None


def _category_parents(db: Session, user_id: int) -> dict[int, Optional[int]]:
    """Дерево категорий пользователя: ``{category_id: parent_id}``.

    Нужно для наследования ставки вниз по дереву (``bonus.rate_chain``).
    """
    rows = db.query(Category.id, Category.parent_id).filter(Category.user_id == user_id).all()
    return {category_id: parent_id for category_id, parent_id in rows}


def _mcc_map(db: Session, user_id: int) -> dict[str, int]:
    """Маппинг MCC → категория пользователя."""
    rows = db.query(CategoryMcc).filter(CategoryMcc.user_id == user_id).all()
    return {row.mcc: row.category_id for row in rows}


def _excluded_mcc(db: Session, user_id: int) -> list[str]:
    """MCC-коды пользователя, исключённые из кэшбэка."""
    rows = db.query(BonusExcludedMcc).filter(BonusExcludedMcc.user_id == user_id).all()
    return [row.mcc for row in rows]


# ============================================================
# НАЧИСЛЕНИЕ ПО ОПЕРАЦИИ
# ============================================================


def remove_accrual(db: Session, transaction_id: int, user_id: int) -> None:
    """Удаляет начисление по операции и возвращает баллы на баланс (без commit)."""
    records = (
        db.query(BonusTransaction)
        .filter(
            BonusTransaction.user_id == user_id,
            BonusTransaction.transaction_id == transaction_id,
            BonusTransaction.type == ACCRUAL,
        )
        .all()
    )
    for record in records:
        bonus_account = (
            db.query(BonusAccount).filter(BonusAccount.id == record.bonus_account_id).first()
        )
        if bonus_account is not None:
            balance = int(bonus_account.points_balance or 0) - int(record.points or 0)
            bonus_account.points_balance = max(0, balance)
        db.delete(record)
    if records:
        db.flush()


def accrue_for_transaction(
    db: Session, user_id: int, transaction: Transaction
) -> Optional[BonusTransaction]:
    """Пересчитывает начисление баллов по операции (без commit).

    Прежнее начисление по операции отменяется (баллы возвращаются на баланс),
    затем начисление считается заново по текущим параметрам операции.
    """
    remove_accrual(db, transaction.id, user_id)
    if transaction.kind != "expense":
        return None
    if transaction.source in NO_ACCRUAL_SOURCES:
        return None

    bonus_account = get_bonus_account(db, user_id, transaction.account_id)
    if bonus_account is None:
        return None

    day = transaction.occurred_at.date()
    rates, base_rate = _month_rates(db, bonus_account.id, day)
    rate, _source, _reason = rules.resolve_transaction_rate(
        transaction.mcc,
        transaction.category_id,
        _mcc_map(db, user_id),
        _excluded_mcc(db, user_id),
        rates,
        _category_parents(db, user_id),
        base_rate,
    )
    points = rules.compute_points(transaction.amount, rate)
    if points <= 0:
        return None

    used = month_accrued(db, bonus_account.id, day)
    points = rules.apply_monthly_limit(points, used, bonus_account.monthly_limit)
    if points <= 0:
        return None

    record = BonusTransaction(
        user_id=user_id,
        bonus_account_id=bonus_account.id,
        transaction_id=transaction.id,
        type=ACCRUAL,
        points=points,
        rate=rate,
        source=transaction.source or "manual",
        date=day,
    )
    db.add(record)
    bonus_account.points_balance = int(bonus_account.points_balance or 0) + points
    db.flush()
    return record


# ============================================================
# ВСПОМОГАТЕЛЬНОЕ: ПОИСК И ПРОВЕРКИ
# ============================================================


def _get_account_or_404(db: Session, user_id: int, account_id: int) -> Account:
    """Счёт пользователя или 404."""
    account = db.query(Account).filter(Account.id == account_id, Account.user_id == user_id).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Счёт не найден")
    return account


def _get_bonus_or_404(db: Session, user_id: int, account_id: int) -> BonusAccount:
    """Бонусная программа счёта пользователя или 404."""
    bonus_account = get_bonus_account(db, user_id, account_id)
    if bonus_account is None:
        raise HTTPException(status_code=404, detail="Бонусная программа не найдена")
    return bonus_account


def _expense_category(db: Session, user_id: int, category_id: int) -> Category:
    """Расходная активная категория пользователя для кэшбэка."""
    category = (
        db.query(Category).filter(Category.id == category_id, Category.user_id == user_id).first()
    )
    if category is None:
        raise HTTPException(status_code=404, detail="Категория не найдена")
    if category.kind != "expense":
        raise HTTPException(status_code=400, detail="Категория кэшбэка должна быть расходной")
    if category.is_archived:
        raise HTTPException(status_code=400, detail="Категория в архиве — выберите другую")
    return category


def redeemed_rub(db: Session, user_id: int, account_id: int, day: date) -> Decimal:
    """Выведено реверсивного кэшбэка (₽) на счёт за календарный месяц дня ``day``."""
    start, end = rules.month_bounds(day)
    total = (
        db.query(func.coalesce(func.sum(Transaction.amount), 0))
        .filter(
            Transaction.user_id == user_id,
            Transaction.account_id == account_id,
            Transaction.source == REDEEM_TX_SOURCE,
            Transaction.occurred_at >= datetime.combine(start, time.min),
            Transaction.occurred_at <= datetime.combine(end, time.max),
        )
        .scalar()
    )
    return _money(total or 0)


def _bonus_account_out(
    db: Session, bonus_account: BonusAccount, day: Optional[date] = None
) -> schemas.BonusAccountOut:
    """Срез бонусного счёта: параметры программы и лимиты текущего месяца."""
    today = day or _today()
    accrued = month_accrued(db, bonus_account.id, today)
    redeemed = redeemed_rub(db, bonus_account.user_id, bonus_account.account_id, today)
    return schemas.BonusAccountOut(
        id=bonus_account.id,
        account_id=bonus_account.account_id,
        program=bonus_account.program,
        points_balance=int(bonus_account.points_balance or 0),
        point_value=bonus_account.point_value,
        monthly_limit=int(bonus_account.monthly_limit or 0),
        level=bonus_account.level,
        accrued_this_month=accrued,
        limit_left=max(0, int(bonus_account.monthly_limit or 0) - accrued),
        redeemed_rub_this_month=redeemed,
        reverse_limit_left=rules.reverse_left(redeemed, rules.REVERSE_LIMIT),
    )


# ============================================================
# БОНУСНЫЙ СЧЁТ: CRUD ПРОГРАММЫ
# ============================================================


def create_bonus_account(
    db: Session, user_id: int, data: schemas.BonusAccountCreate
) -> schemas.BonusAccountOut:
    """Привязка бонусной программы к счёту-карте (один счёт — одна программа)."""
    account = _get_account_or_404(db, user_id, data.account_id)
    if account.type not in BONUS_ACCOUNT_TYPES:
        raise HTTPException(status_code=400, detail="Бонусная программа доступна только для карт")
    if account.is_archived:
        raise HTTPException(status_code=400, detail="Счёт в архиве — выберите другой")
    if get_bonus_account(db, user_id, account.id) is not None:
        raise HTTPException(status_code=400, detail="К счёту уже привязана бонусная программа")
    bonus_account = BonusAccount(
        user_id=user_id,
        account_id=account.id,
        program=data.program,
        point_value=data.point_value,
        monthly_limit=data.monthly_limit,
        level=data.level,
        points_balance=0,
    )
    db.add(bonus_account)
    db.commit()
    db.refresh(bonus_account)
    return _bonus_account_out(db, bonus_account)


def update_bonus_account(
    db: Session, user_id: int, account_id: int, data: schemas.BonusAccountUpdate
) -> schemas.BonusAccountOut:
    """Изменение параметров бонусной программы счёта."""
    bonus_account = _get_bonus_or_404(db, user_id, account_id)
    payload = data.model_dump(exclude_unset=True)
    if payload.get("program") is not None:
        bonus_account.program = payload["program"]
    if payload.get("point_value") is not None:
        bonus_account.point_value = payload["point_value"]
    if payload.get("monthly_limit") is not None:
        bonus_account.monthly_limit = payload["monthly_limit"]
    if "level" in payload:
        bonus_account.level = payload["level"]
    db.commit()
    db.refresh(bonus_account)
    return _bonus_account_out(db, bonus_account)


def delete_bonus_account(db: Session, user_id: int, account_id: int) -> None:
    """Удаление программы: категории и история баллов счёта удаляются.

    Если по счёту уже были списания баллов или вывод кэшбэка
    (``bonus_spend`` / ``bonus_redemption``), программа не удаляется: такие
    операции остаются в аудите и заблокированы от ручной правки.
    """
    bonus_account = _get_bonus_or_404(db, user_id, account_id)
    has_bonus_ops = (
        db.query(Transaction.id)
        .filter(
            Transaction.user_id == user_id,
            Transaction.account_id == bonus_account.account_id,
            Transaction.source.in_((SPEND_SOURCE, REDEEM_TX_SOURCE)),
        )
        .first()
        is not None
    )
    if has_bonus_ops:
        raise HTTPException(
            status_code=400,
            detail="Нельзя удалить программу: по счёту есть списание баллов или вывод кэшбэка",
        )
    db.query(BonusTransaction).filter(BonusTransaction.bonus_account_id == bonus_account.id).delete(
        synchronize_session=False
    )
    db.query(BonusCategory).filter(BonusCategory.bonus_account_id == bonus_account.id).delete(
        synchronize_session=False
    )
    db.delete(bonus_account)
    db.commit()


# ============================================================
# КАТЕГОРИИ КЭШБЭКА НА МЕСЯЦ (СТАВКИ)
# ============================================================


def _categories_out(
    db: Session, bonus_account_id: int, month: int, year: int
) -> list[schemas.BonusCategoryOut]:
    """Категории кэшбэка месяца с названием/иконкой/цветом категории."""
    rows = (
        db.query(BonusCategory, Category)
        .join(Category, Category.id == BonusCategory.category_id)
        .filter(
            BonusCategory.bonus_account_id == bonus_account_id,
            BonusCategory.month == month,
            BonusCategory.year == year,
        )
        .order_by(BonusCategory.id.asc())
        .all()
    )
    return [
        schemas.BonusCategoryOut(
            id=row.id,
            category_id=row.category_id,
            category_name=category.name,
            category_icon=category.icon,
            category_color=category.color,
            rate=row.rate,
            month=row.month,
            year=row.year,
        )
        for row, category in rows
    ]


def list_bonus_categories(
    db: Session,
    user_id: int,
    account_id: int,
    month: Optional[int] = None,
    year: Optional[int] = None,
) -> list[schemas.BonusCategoryOut]:
    """Категории кэшбэка счёта на месяц (по умолчанию — текущий)."""
    bonus_account = _get_bonus_or_404(db, user_id, account_id)
    today = _today()
    return _categories_out(db, bonus_account.id, month or today.month, year or today.year)


def set_bonus_categories(
    db: Session, user_id: int, account_id: int, data: schemas.BonusCategoriesSetIn
) -> list[schemas.BonusCategoryOut]:
    """Задаёт категории кэшбэка на месяц (полностью заменяет прежние).

    ``data.base_rate`` — базовая ставка «Все покупки» месяца
    (``category_id IS NULL``): ``None`` — снять базовую ставку.
    """
    bonus_account = _get_bonus_or_404(db, user_id, account_id)
    seen: set[int] = set()
    for item in data.categories:
        if item.category_id in seen:
            raise HTTPException(status_code=400, detail="Категория указана дважды")
        seen.add(item.category_id)
        _expense_category(db, user_id, item.category_id)
    db.query(BonusCategory).filter(
        BonusCategory.bonus_account_id == bonus_account.id,
        BonusCategory.month == data.month,
        BonusCategory.year == data.year,
    ).delete(synchronize_session=False)
    for item in data.categories:
        db.add(
            BonusCategory(
                bonus_account_id=bonus_account.id,
                category_id=item.category_id,
                rate=item.rate,
                month=data.month,
                year=data.year,
            )
        )
    if data.base_rate is not None:
        db.add(
            BonusCategory(
                bonus_account_id=bonus_account.id,
                category_id=None,
                rate=data.base_rate,
                month=data.month,
                year=data.year,
            )
        )
    db.commit()
    return _categories_out(db, bonus_account.id, data.month, data.year)


# ============================================================
# MCC-МАППИНГ И ИСКЛЮЧЁННЫЕ MCC (ПОЛЬЗОВАТЕЛЬСКИЕ)
# ============================================================


def _normalize_mcc_or_400(mcc: str) -> str:
    """MCC из 4 цифр или 400."""
    code = rules.normalize_mcc(mcc)
    if code is None:
        raise HTTPException(status_code=400, detail="Укажите MCC из 4 цифр")
    return code


def list_category_mcc(db: Session, user_id: int) -> list[schemas.CategoryMccOut]:
    """Связки «MCC → категория» пользователя (по возрастанию MCC)."""
    rows = (
        db.query(CategoryMcc)
        .filter(CategoryMcc.user_id == user_id)
        .order_by(CategoryMcc.mcc.asc())
        .all()
    )
    return [schemas.CategoryMccOut.model_validate(row) for row in rows]


def set_category_mcc(
    db: Session, user_id: int, data: schemas.CategoryMccIn
) -> schemas.CategoryMccOut:
    """Привязка MCC к категории (для MCC уже с маппингом — меняет категорию)."""
    category = _expense_category(db, user_id, data.category_id)
    row = (
        db.query(CategoryMcc)
        .filter(CategoryMcc.user_id == user_id, CategoryMcc.mcc == data.mcc)
        .first()
    )
    if row is None:
        row = CategoryMcc(user_id=user_id, category_id=category.id, mcc=data.mcc)
        db.add(row)
    else:
        row.category_id = category.id
    db.commit()
    db.refresh(row)
    return schemas.CategoryMccOut.model_validate(row)


def delete_category_mcc(db: Session, user_id: int, mcc: str) -> None:
    """Удаление связки MCC → категория."""
    code = _normalize_mcc_or_400(mcc)
    row = (
        db.query(CategoryMcc)
        .filter(CategoryMcc.user_id == user_id, CategoryMcc.mcc == code)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="MCC-код не найден")
    db.delete(row)
    db.commit()


def list_excluded_mcc(db: Session, user_id: int) -> list[schemas.BonusExcludedMccOut]:
    """MCC-коды пользователя, исключённые из начисления кэшбэка."""
    rows = (
        db.query(BonusExcludedMcc)
        .filter(BonusExcludedMcc.user_id == user_id)
        .order_by(BonusExcludedMcc.mcc.asc())
        .all()
    )
    return [schemas.BonusExcludedMccOut.model_validate(row) for row in rows]


def add_excluded_mcc(
    db: Session, user_id: int, data: schemas.BonusExcludedMccIn
) -> schemas.BonusExcludedMccOut:
    """Добавление MCC в список исключений из кэшбэка."""
    exists = (
        db.query(BonusExcludedMcc)
        .filter(BonusExcludedMcc.user_id == user_id, BonusExcludedMcc.mcc == data.mcc)
        .first()
    )
    if exists is not None:
        raise HTTPException(status_code=400, detail="MCC уже в списке исключений")
    row = BonusExcludedMcc(user_id=user_id, mcc=data.mcc)
    db.add(row)
    db.commit()
    db.refresh(row)
    return schemas.BonusExcludedMccOut.model_validate(row)


def delete_excluded_mcc(db: Session, user_id: int, mcc: str) -> None:
    """Удаление MCC из списка исключений."""
    code = _normalize_mcc_or_400(mcc)
    row = (
        db.query(BonusExcludedMcc)
        .filter(BonusExcludedMcc.user_id == user_id, BonusExcludedMcc.mcc == code)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="MCC-код не найден")
    db.delete(row)
    db.commit()


# ============================================================
# ДЕТАЛИ БОНУСНОЙ ПРОГРАММЫ
# ============================================================


def bonus_detail(
    db: Session, user_id: int, account_id: int, day: Optional[date] = None
) -> schemas.BonusDetailOut:
    """Детали программы счёта: баланс, лимиты месяца, категории, история."""
    bonus_account = _get_bonus_or_404(db, user_id, account_id)
    today = day or _today()
    accrued = month_accrued(db, bonus_account.id, today)
    redeemed = redeemed_rub(db, user_id, bonus_account.account_id, today)
    history = (
        db.query(BonusTransaction)
        .filter(BonusTransaction.bonus_account_id == bonus_account.id)
        .order_by(BonusTransaction.date.desc(), BonusTransaction.id.desc())
        .limit(HISTORY_LIMIT)
        .all()
    )
    return schemas.BonusDetailOut(
        account_id=bonus_account.account_id,
        program=bonus_account.program,
        points_balance=int(bonus_account.points_balance or 0),
        point_value=bonus_account.point_value,
        monthly_limit=int(bonus_account.monthly_limit or 0),
        level=bonus_account.level,
        month=today.month,
        year=today.year,
        accrued_this_month=accrued,
        limit_left=max(0, int(bonus_account.monthly_limit or 0) - accrued),
        redeemed_rub_this_month=redeemed,
        reverse_limit_left=rules.reverse_left(redeemed, rules.REVERSE_LIMIT),
        categories=_categories_out(db, bonus_account.id, today.month, today.year),
        base_rate=_base_rate(db, bonus_account.id, today.month, today.year),
        history=[schemas.BonusTransactionOut.model_validate(row) for row in history],
    )


# ============================================================
# ОПЛАТА БАЛЛАМИ (СКИДКА): bonus_spend
# ============================================================


def spend_bonus(db: Session, user_id: int, data: schemas.BonusSpendIn) -> schemas.BonusSpendOut:
    """Покупка «деньги + баллы»: расход ``bonus_spend``, кэшбэк не начисляется."""
    from app.modules.accounting import services

    account, category = services._validate_transaction_refs(
        db, user_id, data.account_id, data.category_id
    )
    if category.kind != "expense":
        raise HTTPException(status_code=400, detail="Категория покупки должна быть расходной")
    bonus_account = _get_bonus_or_404(db, user_id, account.id)
    if not rules.can_spend(int(bonus_account.points_balance or 0), data.points):
        raise HTTPException(
            status_code=400,
            detail=f"Недостаточно баллов: доступно {int(bonus_account.points_balance or 0)}",
        )
    rub = rules.points_to_rub(data.points, bonus_account.point_value)
    total = rules.discount_total(data.money, data.points, bonus_account.point_value)
    occurred_at = (
        services._normalize_dt(data.occurred_at)
        if data.occurred_at is not None
        else datetime.combine(_today(), time.min)
    )
    transaction = Transaction(
        user_id=user_id,
        account_id=account.id,
        category_id=category.id,
        kind="expense",
        amount=total,
        occurred_at=occurred_at,
        comment=data.comment,
        source=SPEND_SOURCE,
        is_system=True,
        mcc=data.mcc,
    )
    db.add(transaction)
    db.flush()
    record = BonusTransaction(
        user_id=user_id,
        bonus_account_id=bonus_account.id,
        transaction_id=transaction.id,
        type=REDEMPTION,
        points=data.points,
        rate=None,
        source=DISCOUNT_SOURCE,
        date=occurred_at.date(),
    )
    db.add(record)
    bonus_account.points_balance = int(bonus_account.points_balance or 0) - data.points
    db.commit()
    db.refresh(transaction)
    db.refresh(record)
    db.refresh(bonus_account)
    return schemas.BonusSpendOut(
        transaction=schemas.TransactionOut.model_validate(transaction),
        bonus_transaction=schemas.BonusTransactionOut.model_validate(record),
        rub=rub,
        points_balance=int(bonus_account.points_balance or 0),
    )


# ============================================================
# КОРРЕКТИРОВКА БАЛАНСА: adjustment
# ============================================================


def adjust_balance(
    db: Session, user_id: int, account_id: int, data: schemas.BonusAdjustIn
) -> schemas.BonusAdjustOut:
    """Ручная корректировка баланса баллов (начальный баланс, правка).

    Создаёт запись истории ``type='adjustment'`` со знаковым ``points``
    (+N — пополнить, −N — списать) и сдвигает ``points_balance`` на ту же
    величину. Это не начисление кэшбэка: месячный лимит (``monthly_limit``)
    не применяется и в начисленном за месяц не учитывается. Баланс в минус
    не уходит — при нехватке баллов 400.
    """
    bonus_account = _get_bonus_or_404(db, user_id, account_id)
    balance = int(bonus_account.points_balance or 0)
    new_balance = balance + data.points
    if new_balance < 0:
        raise HTTPException(
            status_code=400,
            detail=f"Недостаточно баллов: доступно {balance}",
        )
    record = BonusTransaction(
        user_id=user_id,
        bonus_account_id=bonus_account.id,
        transaction_id=None,
        type=ADJUSTMENT,
        points=data.points,
        rate=None,
        source=ADJUST_SOURCE,
        comment=data.comment,
        date=data.record_date or _today(),
    )
    db.add(record)
    bonus_account.points_balance = new_balance
    db.commit()
    db.refresh(record)
    db.refresh(bonus_account)
    return schemas.BonusAdjustOut(
        bonus_transaction=schemas.BonusTransactionOut.model_validate(record),
        points_balance=int(bonus_account.points_balance or 0),
    )


# ============================================================
# РЕВЕРСИВНЫЙ КЭШБЭК: bonus_redemption
# ============================================================


def _cashback_income_category(db: Session, user_id: int) -> Category:
    """Системная категория «Кэшбэк» (income) для реверсивного кэшбэка."""
    category = (
        db.query(Category)
        .filter(
            Category.user_id == user_id,
            Category.kind == "income",
            Category.name == CASHBACK_INCOME_CATEGORY_NAME,
        )
        .first()
    )
    if category is None:
        category = Category(
            user_id=user_id,
            name=CASHBACK_INCOME_CATEGORY_NAME,
            kind="income",
            icon=_CASHBACK_INCOME_ICON,
            color=_CASHBACK_INCOME_COLOR,
            is_system=True,
        )
        db.add(category)
    else:
        if not category.is_system:
            category.is_system = True
        if category.is_archived:
            category.is_archived = False
    db.flush()
    return category


def reverse_cashback(
    db: Session, user_id: int, data: schemas.ReverseCashbackIn
) -> schemas.ReverseCashbackOut:
    """Вывод начисленного за покупку кэшбэка деньгами (``bonus_redemption``).

    Условия: покупка не старше 30 дней, по ней есть начисление, кэшбэк ещё не
    выводился, вывод укладывается в месячный лимит (10 000 ₽) и хватает баллов.
    """
    from app.modules.accounting import services

    purchase = services._get_transaction_or_404(db, user_id, data.transaction_id)
    if purchase.kind != "expense":
        raise HTTPException(
            status_code=400, detail="Реверсивный кэшбэк доступен только для расхода"
        )
    if purchase.source in NO_ACCRUAL_SOURCES:
        raise HTTPException(
            status_code=400, detail="За покупку, оплаченную баллами, кэшбэк не начислялся"
        )
    bonus_account = _get_bonus_or_404(db, user_id, purchase.account_id)
    already = (
        db.query(BonusTransaction)
        .filter(
            BonusTransaction.bonus_account_id == bonus_account.id,
            BonusTransaction.transaction_id == purchase.id,
            BonusTransaction.type == REDEMPTION,
            BonusTransaction.source == REVERSE_SOURCE,
        )
        .first()
    )
    if already is not None:
        raise HTTPException(
            status_code=400, detail="Реверсивный кэшбэк по этой покупке уже выведен"
        )
    today = _today()
    if not rules.is_reversible(purchase.occurred_at.date(), today):
        raise HTTPException(
            status_code=400,
            detail=(
                "Реверсивный кэшбэк доступен только для покупок "
                f"не старше {rules.REVERSE_MAX_AGE_DAYS} дней"
            ),
        )
    accrual = (
        db.query(BonusTransaction)
        .filter(
            BonusTransaction.bonus_account_id == bonus_account.id,
            BonusTransaction.transaction_id == purchase.id,
            BonusTransaction.type == ACCRUAL,
        )
        .first()
    )
    if accrual is None or int(accrual.points or 0) <= 0:
        raise HTTPException(status_code=400, detail="По покупке не начислялись баллы")
    points = int(accrual.points)
    balance = int(bonus_account.points_balance or 0)
    if not rules.can_spend(balance, points):
        raise HTTPException(
            status_code=400, detail=f"Недостаточно баллов для вывода: доступно {balance}"
        )
    occurred_at = (
        services._normalize_dt(data.occurred_at)
        if data.occurred_at is not None
        else datetime.combine(today, time.min)
    )
    rub = rules.points_to_rub(points, bonus_account.point_value)
    used_rub = redeemed_rub(db, user_id, bonus_account.account_id, occurred_at.date())
    if not rules.can_reverse(rub, used_rub, rules.REVERSE_LIMIT):
        left = rules.reverse_left(used_rub, rules.REVERSE_LIMIT)
        raise HTTPException(
            status_code=400,
            detail=f"Превышен месячный лимит вывода кэшбэка: осталось {left} ₽",
        )
    category = _cashback_income_category(db, user_id)
    purchase_date = purchase.occurred_at.date().isoformat()
    transaction = Transaction(
        user_id=user_id,
        account_id=bonus_account.account_id,
        category_id=category.id,
        kind="income",
        amount=rub,
        occurred_at=occurred_at,
        comment=data.comment or f"Реверсивный кэшбэк за покупку от {purchase_date}",
        source=REDEEM_TX_SOURCE,
        is_system=True,
    )
    db.add(transaction)
    db.flush()
    record = BonusTransaction(
        user_id=user_id,
        bonus_account_id=bonus_account.id,
        transaction_id=purchase.id,
        type=REDEMPTION,
        points=points,
        rate=accrual.rate,
        source=REVERSE_SOURCE,
        date=occurred_at.date(),
    )
    db.add(record)
    bonus_account.points_balance = balance - points
    db.commit()
    db.refresh(transaction)
    db.refresh(record)
    db.refresh(bonus_account)
    return schemas.ReverseCashbackOut(
        transaction=schemas.TransactionOut.model_validate(transaction),
        bonus_transaction=schemas.BonusTransactionOut.model_validate(record),
        points=points,
        rub=rub,
        points_balance=int(bonus_account.points_balance or 0),
    )
