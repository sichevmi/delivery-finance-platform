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
    """Счёт (кошелёк): наличные, карта, банк, накопления."""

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
    is_archived = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Transaction(Base):
    """Операция (доход/расход) по счёту и категории.

    ``kind`` дублирует ``category.kind`` для быстрых фильтров/агрегаций;
    при создании/обновлении сервис проверяет совпадение.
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
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
