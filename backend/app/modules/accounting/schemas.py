"""Pydantic-схемы подсистемы «Домашняя бухгалтерия».

Ключи ответов — camelCase (как в остальных API проекта, см. analytics),
на вход принимаются и camelCase (алиасы), и snake_case.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel

AccountType = Literal["cash", "card", "savings", "split"]
Kind = Literal["income", "expense"]
# Вид операции: у перевода нет категории, есть счёт-получатель.
TransactionKind = Literal["income", "expense", "transfer"]
ConditionType = Literal["daily_spend"]
InterestPayout = Literal["daily"]
TransactionSource = Literal["manual", "interest", "import", "split_purchase", "split_payment"]
SplitFrequency = Literal["monthly", "biweekly"]
SplitStrategy = Literal["recalc", "credit_next"]

# Ставки — в процентах годовых (13.000 = 13%).
RATE_MAX = Decimal("1000")


class AccountingBase(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


# ============================================================
# СЧЕТА
# ============================================================


class AccountCreate(AccountingBase):
    name: str = Field(min_length=1, max_length=120)
    type: AccountType = "cash"
    currency: str = Field(default="RUB", min_length=3, max_length=3)
    initial_balance: Decimal = Field(default=Decimal("0.00"))
    # --- проценты по накопительному счёту (type='savings') ---
    interest_rate: Optional[Decimal] = Field(default=None, ge=0, le=RATE_MAX)
    interest_rate_promo: Optional[Decimal] = Field(default=None, ge=0, le=RATE_MAX)
    promo_until: Optional[date] = None
    interest_rate_conditional: Optional[Decimal] = Field(default=None, ge=0, le=RATE_MAX)
    condition_account_id: Optional[int] = None
    interest_payout: InterestPayout = "daily"
    condition_type: Optional[ConditionType] = None
    condition_amount: Optional[Decimal] = Field(default=None, ge=0)
    # --- сплит (type='split') ---
    credit_limit: Optional[Decimal] = Field(default=None, gt=0)
    payment_account_id: Optional[int] = None

    @field_validator("currency")
    @classmethod
    def _currency_upper(cls, v: str) -> str:
        return v.upper()


class AccountUpdate(AccountingBase):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    type: Optional[AccountType] = None
    currency: Optional[str] = Field(default=None, min_length=3, max_length=3)
    initial_balance: Optional[Decimal] = None
    is_archived: Optional[bool] = None
    # --- проценты: явный null в PATCH очищает значение ---
    interest_rate: Optional[Decimal] = Field(default=None, ge=0, le=RATE_MAX)
    interest_rate_promo: Optional[Decimal] = Field(default=None, ge=0, le=RATE_MAX)
    promo_until: Optional[date] = None
    interest_rate_conditional: Optional[Decimal] = Field(default=None, ge=0, le=RATE_MAX)
    condition_account_id: Optional[int] = None
    interest_payout: Optional[InterestPayout] = None
    condition_type: Optional[ConditionType] = None
    condition_amount: Optional[Decimal] = Field(default=None, ge=0)
    # --- сплит: явный null в PATCH очищает значение ---
    credit_limit: Optional[Decimal] = Field(default=None, gt=0)
    payment_account_id: Optional[int] = None

    @field_validator("currency")
    @classmethod
    def _currency_upper(cls, v: Optional[str]) -> Optional[str]:
        return v.upper() if v is not None else v


class AccountOut(AccountingBase):
    id: int
    name: str
    type: str
    currency: str
    initial_balance: Decimal
    balance: Decimal = Field(default=Decimal("0.00"))
    interest_rate: Optional[Decimal] = None
    interest_rate_promo: Optional[Decimal] = None
    promo_until: Optional[date] = None
    interest_rate_conditional: Optional[Decimal] = None
    condition_account_id: Optional[int] = None
    interest_payout: str = "daily"
    condition_type: Optional[str] = None
    condition_amount: Optional[Decimal] = None
    # --- сплит (вычисляемые поля заполняются только для type='split') ---
    credit_limit: Optional[Decimal] = None
    payment_account_id: Optional[int] = None
    debt: Optional[Decimal] = None  # сумма неоплаченных платежей активных покупок
    available: Optional[Decimal] = None  # credit_limit - debt
    nearest_payment_date: Optional[date] = None
    nearest_payment_amount: Optional[Decimal] = None
    is_archived: bool
    created_at: Optional[datetime]
    updated_at: Optional[datetime]


# ============================================================
# КАТЕГОРИИ
# ============================================================


class CategoryCreate(AccountingBase):
    name: str = Field(min_length=1, max_length=120)
    kind: Kind
    parent_id: Optional[int] = None
    icon: Optional[str] = Field(default=None, max_length=32)
    color: Optional[str] = Field(default=None, max_length=16)


class CategoryUpdate(AccountingBase):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    parent_id: Optional[int] = None
    icon: Optional[str] = Field(default=None, max_length=32)
    color: Optional[str] = Field(default=None, max_length=16)
    is_archived: Optional[bool] = None


class CategoryOut(AccountingBase):
    id: int
    name: str
    kind: str
    parent_id: Optional[int]
    icon: Optional[str]
    color: Optional[str]
    is_system: bool = False
    is_archived: bool
    created_at: Optional[datetime]
    updated_at: Optional[datetime]


# ============================================================
# ОПЕРАЦИИ
# ============================================================


class TransactionCreate(AccountingBase):
    account_id: int
    category_id: int
    amount: Decimal = Field(gt=0, decimal_places=None)
    occurred_at: datetime
    comment: Optional[str] = Field(default=None, max_length=500)


class TransferCreate(AccountingBase):
    """Перевод между счетами: списание с ``from_account_id``, зачисление на ``to_account_id``."""

    from_account_id: int
    to_account_id: int
    amount: Decimal = Field(gt=0, decimal_places=None)
    occurred_at: datetime
    comment: Optional[str] = Field(default=None, max_length=500)


class TransactionUpdate(AccountingBase):
    account_id: Optional[int] = None
    category_id: Optional[int] = None
    amount: Optional[Decimal] = Field(default=None, gt=0)
    occurred_at: Optional[datetime] = None
    comment: Optional[str] = Field(default=None, max_length=500)
    # Только для kind='transfer': счёт-получатель (``account_id`` = счёт-источник).
    to_account_id: Optional[int] = None


class TransactionOut(AccountingBase):
    id: int
    account_id: int
    category_id: Optional[int] = None  # NULL у перевода
    to_account_id: Optional[int] = None  # счёт-получатель перевода
    transfer_group_id: Optional[str] = None
    kind: str
    amount: Decimal
    occurred_at: datetime
    comment: Optional[str]
    source: str = "manual"
    is_system: bool = False
    created_at: Optional[datetime]
    updated_at: Optional[datetime]


class TransactionListOut(AccountingBase):
    items: list[TransactionOut]
    total: int
    limit: int
    offset: int
    sum_income: Decimal
    sum_expense: Decimal
    sum_transfer: Decimal = Field(default=Decimal("0.00"))


# ============================================================
# ОТЧЁТЫ
# ============================================================


class ReportSummaryOut(AccountingBase):
    income: Decimal
    expense: Decimal
    balance: Decimal
    transactions_count: int


class CategoryReportItem(AccountingBase):
    category_id: int
    name: str
    amount: Decimal
    share: float


class CategoryReportOut(AccountingBase):
    kind: str
    total: Decimal
    items: list[CategoryReportItem]


class MonthlyPoint(AccountingBase):
    month: int
    label: str
    income: Decimal
    expense: Decimal
    balance: Decimal


class MonthlyReportOut(AccountingBase):
    year: int
    months: list[MonthlyPoint]


class DailyPoint(AccountingBase):
    date: str  # YYYY-MM-DD (UTC)
    amount: Decimal


class DailyReportOut(AccountingBase):
    kind: str
    total: Decimal
    items: list[DailyPoint]


# ============================================================
# СПЛИТ (кредитная карта с лимитом и графиком платежей)
# ============================================================


class SplitPreviewIn(AccountingBase):
    amount: Decimal = Field(gt=0)
    term_months: int
    frequency: SplitFrequency = "monthly"
    purchase_date: Optional[date] = None
    first_payment_date: Optional[date] = None


class SplitScheduleItem(AccountingBase):
    due_date: date
    amount: Decimal


class SplitPreviewOut(AccountingBase):
    first_payment_date: date
    payments_count: int
    payment_amount: Decimal
    last_payment_amount: Decimal
    total: Decimal
    overpay: Decimal
    schedule: list[SplitScheduleItem]


class SplitPurchaseCreate(AccountingBase):
    account_id: int
    category_id: int
    amount: Decimal = Field(gt=0)
    purchase_date: date
    term_months: int
    frequency: SplitFrequency = "monthly"
    first_payment_date: Optional[date] = None
    comment: Optional[str] = Field(default=None, max_length=500)


class SplitPaymentOut(AccountingBase):
    id: int
    purchase_id: int
    account_id: int
    due_date: date
    amount: Decimal
    paid: bool
    paid_date: Optional[date] = None
    # эффективный статус: paid | overdue | pending (в БД только paid/pending)
    status: str
    # early — оплачен раньше даты платежа, scheduled — в дату или позже
    paid_kind: Optional[str] = None
    transaction_id: Optional[int] = None


class SplitPurchaseOut(AccountingBase):
    id: int
    account_id: int
    amount: Decimal
    purchase_date: date
    term_months: int
    frequency: str
    first_payment_date: date
    payment_amount: Decimal
    status: str
    transaction_id: Optional[int] = None
    paid_amount: Decimal = Field(default=Decimal("0.00"))  # оплачено
    remaining_amount: Decimal = Field(default=Decimal("0.00"))  # остаток (сумма pending)
    payments_paid: int = 0
    payments_total: int = 0
    progress: float = 0.0  # доля оплаченного, % (0..100)
    payments: list[SplitPaymentOut] = Field(default_factory=list)


class SplitPayIn(AccountingBase):
    payment_ids: list[int] = Field(min_length=1)
    from_account_id: Optional[int] = None
    paid_date: Optional[date] = None
    comment: Optional[str] = Field(default=None, max_length=500)


class SplitPrepayIn(AccountingBase):
    amount: Decimal = Field(gt=0)
    # recalc — пересчитать будущие платежи; credit_next — закрыть ближайшие
    strategy: SplitStrategy = "recalc"
    from_account_id: Optional[int] = None
    paid_date: Optional[date] = None
    comment: Optional[str] = Field(default=None, max_length=500)


class SplitPayOut(AccountingBase):
    """Результат оплаты/досрочного погашения: перевод + покупка с новым графиком."""

    transaction_id: int
    amount: Decimal
    purchase: SplitPurchaseOut


class SplitUpcomingItem(AccountingBase):
    """Агрегат платежей по дате: сумма всех pending на дату («1 янв — 7 744 ₽»)."""

    date: date
    amount: Decimal
    count: int
    is_overdue: bool = False


class SplitUpcomingOut(AccountingBase):
    items: list[SplitUpcomingItem] = Field(default_factory=list)
    total: Decimal = Field(default=Decimal("0.00"))
