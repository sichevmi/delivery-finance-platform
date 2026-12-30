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
    """Счёт (кошелёк): наличные (cash), карта (card), накопительный счёт (savings),
    «Сплит» (split), «Кредитная карта» (credit_card) и «Кредит» (credit).

    Для ``savings`` хранятся параметры ежедневного начисления процентов:
    базовая ставка, промо-ставка со сроком действия, условная ставка
    (применяется, если по ``condition_account_id`` был расход за день),
    а также тип/сумма условия. Ставки — в процентах годовых.

    Для ``credit_card`` хранятся условия льготного периода: день выписки
    (``statement_day``, фикс 8), день платежа (``payment_day``, фикс 1),
    длина грейса в днях и лимит переводов за расчётный месяц.

    Для ``credit`` (кредит) хранятся сумма (``credit_limit``), ставка
    (``interest_rate``), срок в месяцах (``term_months``), тип платежей
    (``payment_type``: annuity | differentiated) и дата первого платежа
    (``first_payment_date``). ``payment_account_id`` обязателен — счёт,
    на который пришла выдача и с которого идут погашения.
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
    # --- сплит (только type='split'): кредитный лимит и счёт-источник платежей ---
    credit_limit = Column(Numeric(12, 2), nullable=True)
    payment_account_id = Column(
        Integer,
        ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_accounts.id", ondelete="SET NULL"),
        nullable=True,
    )
    # --- кредитная карта (только type='credit_card'): льготный период и лимит переводов ---
    statement_day = Column(Integer, nullable=True)  # день выписки (фикс 8)
    payment_day = Column(Integer, nullable=True)  # день платежа (фикс 1)
    grace_period_days = Column(Integer, nullable=True)  # длина грейса, дней (по умолчанию 55)
    transfer_limit = Column(Numeric(12, 2), nullable=True)  # лимит переводов за расчётный месяц
    # --- кредит (только type='credit'): срок, тип платежей, дата первого платежа ---
    term_months = Column(Integer, nullable=True)  # срок кредита, месяцев
    payment_type = Column(String(14), nullable=True)  # annuity | differentiated
    first_payment_date = Column(Date, nullable=True)  # дата первого платежа (вводится вручную)
    disbursement_transaction_id = Column(
        Integer,
        ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_transactions.id", ondelete="SET NULL"),
        nullable=True,
    )  # выдача кредита (income на счёт-источник, source='credit_disbursement')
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
    # для kind='transfer' — счёт-ИСТОЧНИК (списание), для income/expense — обычный счёт операции
    account_id = Column(Integer, ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_accounts.id"), nullable=False)
    # NULL только у kind='transfer' (перевод идёт без категории)
    category_id = Column(
        Integer, ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_categories.id"), nullable=True
    )
    # для kind='transfer' — счёт-ПОЛУЧАТЕЛЬ (зачисление), для income/expense — NULL
    to_account_id = Column(
        Integer,
        ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_accounts.id", ondelete="SET NULL"),
        nullable=True,
    )
    # UUID бизнес-операции-перевода (одинаков у переводов одной операции)
    transfer_group_id = Column(String(36), nullable=True)
    kind = Column(String(10), nullable=False)  # income | expense | transfer
    amount = Column(Numeric(12, 2), nullable=False)
    occurred_at = Column(DateTime, nullable=False)
    comment = Column(String(500), nullable=True)
    # manual | interest | import | split_purchase | split_payment
    # | credit_disbursement | credit_payment | credit_interest
    source = Column(String(20), nullable=False, default="manual")
    is_system = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SplitPurchase(Base):
    """Покупка в «Сплит» (кредитная карта с лимитом и графиком платежей).

    Покупка создаёт расходную операцию на сплит-счёте (``transaction_id``)
    и график равных платежей в ``acc_split_payments``. Долг счёта —
    сумма ``amount`` ещё не оплаченных платежей активных покупок.
    """

    __tablename__ = "acc_split_purchases"
    __table_args__ = (
        Index("ix_acc_split_purchases_user", "user_id"),
        Index("ix_acc_split_purchases_account", "account_id"),
        {"schema": ACCOUNTING_SCHEMA},
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    account_id = Column(Integer, ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_accounts.id"), nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)
    purchase_date = Column(Date, nullable=False)
    term_months = Column(Integer, nullable=False)  # 2 | 4 | 6 | 12 | 24
    frequency = Column(String(10), nullable=False)  # monthly | biweekly
    first_payment_date = Column(Date, nullable=False)
    payment_amount = Column(
        Numeric(12, 2), nullable=False
    )  # размер платежа (последний может отличаться)
    status = Column(String(10), nullable=False, default="active")  # active | closed
    transaction_id = Column(
        Integer,
        ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_transactions.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SplitPayment(Base):
    """Строка графика платежей по покупке в «Сплит».

    В БД ``status`` только ``pending`` / ``paid``; «просрочен» вычисляется
    на чтении (``pending`` и ``due_date < today``). ``transaction_id`` —
    перевод, которым закрыта строка (для аудита).
    """

    __tablename__ = "acc_split_payments"
    __table_args__ = (
        Index("ix_acc_split_payments_purchase", "purchase_id"),
        Index("ix_acc_split_payments_account_due", "account_id", "due_date"),
        Index("ix_acc_split_payments_status_due", "status", "due_date"),
        {"schema": ACCOUNTING_SCHEMA},
    )

    id = Column(Integer, primary_key=True, index=True)
    purchase_id = Column(
        Integer,
        ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_split_purchases.id", ondelete="CASCADE"),
        nullable=False,
    )
    account_id = Column(Integer, ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_accounts.id"), nullable=False)
    due_date = Column(Date, nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)
    paid = Column(Boolean, nullable=False, default=False)
    paid_date = Column(Date, nullable=True)
    status = Column(String(10), nullable=False, default="pending")  # pending | paid
    transaction_id = Column(
        Integer,
        ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_transactions.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class CreditPayment(Base):
    """Строка графика платежей по кредиту (``type='credit'``).

    ``amount`` = ``principal`` + ``interest``. В БД ``status`` только
    ``pending`` / ``paid``; «просрочен» вычисляется на чтении (``pending`` и
    ``due_date < today``). ``transaction_id`` — перевод «счёт-источник →
    кредит» на основной долг (``source='credit_payment'``),
    ``interest_transaction_id`` — расход на проценты отдельной операцией
    (``source='credit_interest'``, категория «Проценты по кредиту»).
    ``paid_amount`` — фактически уплаченная сумма по строке (``amount`` после
    оплаты с отклонением от графика; NULL у неоплаченных строк).
    """

    __tablename__ = "acc_credit_payments"
    __table_args__ = (
        Index("ix_acc_credit_payments_user", "user_id"),
        Index("ix_acc_credit_payments_account_due", "account_id", "due_date"),
        Index("ix_acc_credit_payments_status_due", "status", "due_date"),
        {"schema": ACCOUNTING_SCHEMA},
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    account_id = Column(Integer, ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_accounts.id"), nullable=False)
    due_date = Column(Date, nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)  # principal + interest
    principal = Column(Numeric(12, 2), nullable=False)  # основной долг
    interest = Column(Numeric(12, 2), nullable=False)  # проценты
    # Фактическая уплаченная сумма по строке при оплате: план + отклонение
    # фактического платежа банка (NULL — строка ещё не оплачена).
    paid_amount = Column(Numeric(12, 2), nullable=True)
    paid = Column(Boolean, nullable=False, default=False)
    paid_date = Column(Date, nullable=True)
    status = Column(String(10), nullable=False, default="pending")  # pending | paid
    transaction_id = Column(
        Integer,
        ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_transactions.id", ondelete="SET NULL"),
        nullable=True,
    )
    interest_transaction_id = Column(
        Integer,
        ForeignKey(f"{ACCOUNTING_SCHEMA}.acc_transactions.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
