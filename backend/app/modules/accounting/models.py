"""Модели подсистемы «Домашняя бухгалтерия».

Изолированы в отдельной схеме БД ``accounting`` и не пересекаются с
таблицами доставки/смен/аналитики (они живут в ``public``).
FK на пользователя — без указания схемы (``users.id`` → ``public.users``).
"""

from datetime import datetime
from decimal import Decimal

from app.core.database import Base
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
)

ACCOUNTING_SCHEMA = "accounting"

ZERO = Decimal("0.00")


class Account(Base):
    """Счёт (кошелёк): наличные (cash), карта (card), накопительный счёт (savings).

    Для ``savings`` хранятся параметры ежедневного начисления процентов:
    базовая ставка, промо-ставка со сроком действия, условная ставка
    (применяется, если по ``condition_account_id`` был расход за день),
    а также тип/сумма условия. Ставки — в процентах годовых.
    """

    __tablename__ = "acc_accounts"
    __table_args__ = (
        Index("ix_acc_accounts_user", "user_id"),
        {"schema": ACCOUNTING_SCHEMA},
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(120), nullable=False)
    type = Column(String(20), nullable=False, default="cash")
    currency = Column(String(3), nullable=False, default="RUB")
    initial_balance = Column(Numeric(12, 2), nullable=False, default=ZERO)
    # --- проценты по накопительному счёту (только type='savings') ---
    interest_rate = Column(Numeric(6, 3), nullable=True)  # % годовых (базовая)
    interest_rate_promo = Column(Numeric(6, 3), nullable=True)  # % годовых (промо)
    promo_until = Column(Date, nullable=True)  # промо действует по эту дату (вкл.)
    interest_rate_conditional = Column(Numeric(6, 3), nullable=True)  # % годовых (условная)
    condition_account_id = Column(
        Integer,
        ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_accounts.id", ondelete="SET NULL"),
        nullable=True,
    )
    interest_payout = Column(String(20), nullable=False, default="daily")
    condition_type = Column(String(20), nullable=True)  # например, daily_spend
    condition_amount = Column(Numeric(12, 2), nullable=True)  # порог суммы расходов
    is_archived = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Category(Base):
    """Категория дохода или расхода."""

    __tablename__ = "acc_categories"
    __table_args__ = (
        Index("ix_acc_categories_user_kind", "user_id", "kind"),
        {"schema": ACCOUNTING_SCHEMA},
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(120), nullable=False)
    kind = Column(String(10), nullable=False)  # income | expense
    parent_id = Column(Integer, ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_categories.id"), nullable=True)
    icon = Column(String(32), nullable=True)
    color = Column(String(16), nullable=True)
    is_system = Column(Boolean, nullable=False, default=False)  # системная («Проценты по вкладу»)
    is_archived = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Transaction(Base):
    """Операция (доход/расход) по счёту и категории.

    ``kind`` дублирует ``category.kind`` для быстрых фильтров/агрегаций;
    при создании/обновлении сервис проверяет совпадение.

    ``source`` — происхождение операции: ``manual`` (ввёл пользователь),
    ``interest`` (начисление процентов по накопительному счёту), ``import``
    (резерв под импорт). ``is_system`` — только визуальная пометка «%»:
    такие операции остаются полностью редактируемыми и удаляемыми.
    """

    __tablename__ = "acc_transactions"
    __table_args__ = (
        Index("ix_acc_transactions_user_occurred", "user_id", "occurred_at"),
        Index("ix_acc_transactions_user_category", "user_id", "category_id"),
        {"schema": ACCOUNTING_SCHEMA},
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    account_id = Column(Integer, ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_accounts.id"), nullable=False)
    category_id = Column(
        Integer, ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_categories.id"), nullable=False
    )
    kind = Column(String(10), nullable=False)  # income | expense
    amount = Column(Numeric(12, 2), nullable=False)
    occurred_at = Column(DateTime, nullable=False)
    comment = Column(String(500), nullable=True)
    source = Column(String(20), nullable=False, default="manual")  # manual | interest | import
    is_system = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
