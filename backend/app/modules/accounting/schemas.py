"""Pydantic-схемы подсистемы «Домашняя бухгалтерия».

Ключи ответов — camelCase (как в остальных API проекта, см. analytics),
на вход принимаются и camelCase (алиасы), и snake_case.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel

AccountType = Literal["cash", "card", "savings", "split", "credit_card", "credit"]
Kind = Literal["income", "expense"]
# Вид операции: у перевода нет категории, есть счёт-получатель.
TransactionKind = Literal["income", "expense", "transfer"]
# Детализация отчёта по категориям: плоско или агрегат по поддереву.
CategoryReportLevel = Literal["all", "parent"]
ConditionType = Literal["daily_spend"]
InterestPayout = Literal["daily"]
TransactionSource = Literal[
    "manual",
    "interest",
    "import",
    "split_purchase",
    "split_payment",
    "credit_disbursement",
    "credit_payment",
    "credit_interest",
    "bonus_spend",
    "bonus_redemption",
    "auto_topup",
]
SplitFrequency = Literal["monthly", "biweekly"]
SplitStrategy = Literal["recalc", "credit_next"]
# Тип платежей по кредиту: аннуитет (равные платежи) | дифференцированный.
PaymentType = Literal["annuity", "differentiated"]
# Стратегия досрочного погашения кредита: пересчёт платежа | сокращение срока.
CreditPrepayStrategy = Literal["payment", "term"]

# Ставки — в процентах годовых (13.000 = 13%).
RATE_MAX = Decimal("1000")


def _clean_mcc(value: Optional[str]) -> Optional[str]:
    """Нормализует MCC: 4 цифры; пустая строка → None; иначе ошибка валидации."""
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    if len(text) != 4 or not text.isdigit():
        raise ValueError("MCC должен состоять из 4 цифр")
    return text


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
    # --- авто-пополнение карты (type='card'): счёт-источник, флаг, месячный лимит ---
    funding_account_id: Optional[int] = None
    funding_enabled: bool = False
    funding_limit: Optional[Decimal] = Field(default=None, gt=0)
    # --- кредитная карта (type='credit_card') ---
    statement_day: Optional[int] = None  # день выписки (фикс 8, иное — 400)
    payment_day: Optional[int] = None  # день платежа (фикс 1, иное — 400)
    grace_period_days: Optional[int] = Field(default=None, gt=0, le=120)
    transfer_limit: Optional[Decimal] = Field(default=None, ge=0)
    # --- кредит (type='credit'): срок, тип платежей, дата первого платежа ---
    term_months: Optional[int] = Field(default=None, ge=1, le=600)
    payment_type: Optional[PaymentType] = None
    first_payment_date: Optional[date] = None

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
    # --- авто-пополнение карты: явный null в PATCH очищает источник/лимит ---
    funding_account_id: Optional[int] = None
    funding_enabled: Optional[bool] = None
    funding_limit: Optional[Decimal] = Field(default=None, gt=0)
    # --- кредитная карта: явный null в PATCH очищает transfer_limit ---
    statement_day: Optional[int] = None
    payment_day: Optional[int] = None
    grace_period_days: Optional[int] = Field(default=None, gt=0, le=120)
    transfer_limit: Optional[Decimal] = Field(default=None, ge=0)
    # --- кредит: условия пересобирают график (до первой оплаты) ---
    term_months: Optional[int] = Field(default=None, ge=1, le=600)
    payment_type: Optional[PaymentType] = None
    first_payment_date: Optional[date] = None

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
    # --- авто-пополнение карты (type='card') ---
    funding_account_id: Optional[int] = None  # счёт-источник (savings)
    funding_enabled: bool = False  # авто-пополнение включено
    funding_limit: Optional[Decimal] = None  # лимит за календарный месяц (NULL — без лимита)
    # --- кредитная карта (type='credit_card'): условия льготного периода ---
    statement_day: Optional[int] = None  # день выписки (8)
    payment_day: Optional[int] = None  # день платежа (1)
    grace_period_days: Optional[int] = None  # длина грейса, дней
    transfer_limit: Optional[Decimal] = None  # лимит переводов за расчётный месяц (8–7)
    # --- кредитная карта: вычисляемые поля (только для type='credit_card') ---
    statement_date: Optional[date] = None  # последняя выписка (8-е)
    grace_days_left: Optional[int] = None  # дней до ближайшей даты платежа
    grace_burned: Optional[bool] = None  # грейс сгорел: долг выписки не погашен к 1-му
    transfer_limit_spent: Optional[Decimal] = None  # переводов за расчётный месяц (8–7)
    transfer_limit_remaining: Optional[Decimal] = None  # осталось (>= 0)
    transfer_limit_progress: Optional[float] = None  # потрачено / лимит * 100
    # --- кредит (type='credit'): условия ---
    term_months: Optional[int] = None  # срок кредита, месяцев
    payment_type: Optional[str] = None  # annuity | differentiated
    first_payment_date: Optional[date] = None  # дата первого платежа
    # --- кредит: вычисляемые поля (только для type='credit') ---
    monthly_payment: Optional[Decimal] = None  # платёж (аннуитет) / первый платёж (дифф.)
    total_interest: Optional[Decimal] = None  # проценты за весь срок по графику
    total_payment: Optional[Decimal] = None  # сумма всех платежей по графику
    paid_amount: Optional[Decimal] = None  # выплачено всего (principal + interest)
    paid_principal: Optional[Decimal] = None  # выплачено основного долга
    paid_interest: Optional[Decimal] = None  # выплачено процентов
    payments_paid: Optional[int] = None  # оплачено платежей
    payments_total: Optional[int] = None  # всего платежей в графике
    progress: Optional[float] = None  # доля погашенного основного долга, % (0..100)
    # --- бонусы (кэшбэк): заполняется, если к счёту привязана программа ---
    bonus_program: Optional[str] = None  # yandex_pay | tinkoff
    bonus_points: Optional[int] = None  # баланс баллов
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
    # MCC операции (4 цифры) — основа выбора категории кэшбэка
    mcc: Optional[str] = None

    @field_validator("mcc")
    @classmethod
    def _mcc_clean(cls, v: Optional[str]) -> Optional[str]:
        return _clean_mcc(v)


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
    # MCC операции (4 цифры); пустая строка/None — очистить
    mcc: Optional[str] = None

    @field_validator("mcc")
    @classmethod
    def _mcc_clean(cls, v: Optional[str]) -> Optional[str]:
        return _clean_mcc(v)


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
    mcc: Optional[str] = None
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
    """Оплата строк графика сплита (плановый или досрочный платёж по строкам)."""

    payment_ids: list[int] = Field(min_length=1)
    # фактическая сумма платежа; None — сумма выбранных строк графика
    amount: Optional[Decimal] = Field(default=None, gt=0)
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
    # отклонение фактического платежа от плана (ушло в хвост графика)
    deviation: Decimal = Field(default=Decimal("0.00"))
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


# ============================================================
# КРЕДИТНАЯ КАРТА (льготный период, выписка 8-е, платёж 1-е)
# ============================================================


class CreditCardChargeOut(AccountingBase):
    """Трата по кредитной карте (покупка или перевод С карты) и её грейс."""

    id: int
    kind: str  # expense — покупка, transfer — перевод С карты
    amount: Decimal
    occurred_at: datetime
    comment: Optional[str] = None
    category_id: Optional[int] = None
    category_name: Optional[str] = None
    to_account_id: Optional[int] = None  # для перевода С карты
    to_account_name: Optional[str] = None
    statement_date: date  # выписка (8-е), в которую попадёт трата
    payment_due_date: date  # дата платежа (1-е) — конец грейса
    grace_days: int  # дней грейса от даты траты до даты платежа
    status: str  # paid | pending | burned — статус выписки траты
    in_current_period: bool = False  # попадает в текущий расчётный месяц (8–7)


class CreditCardStatementOut(AccountingBase):
    """Выписка (8-е): начислено, погашено, остаток и статус грейса."""

    statement_date: date
    payment_due_date: date
    charged: Decimal  # сумма трат выписки
    repaid: Decimal  # погашено (FIFO)
    repaid_on_time: Decimal  # погашено не позже даты платежа
    outstanding: Decimal  # остаток долга выписки
    status: str  # paid | pending | burned


class CreditCardDetailOut(AccountingBase):
    """Детали кредитной карты: расчётный месяц, выписки, траты, платежи."""

    account: AccountOut
    period_start: date  # начало текущего расчётного месяца (8-е)
    period_end: date  # конец текущего расчётного месяца (7-е)
    next_statement_date: date  # ближайшая выписка (8-е)
    statements: list[CreditCardStatementOut] = Field(default_factory=list)
    charges: list[CreditCardChargeOut] = Field(default_factory=list)
    upcoming_payments: list[CreditCardStatementOut] = Field(default_factory=list)
    operations: list[TransactionOut] = Field(default_factory=list)


# ============================================================
# КРЕДИТ (аннуитет / дифференцированные платежи, график, проценты)
# ============================================================


class CreditScheduleItem(AccountingBase):
    """Строка графика кредита: платёж, основной долг, проценты, остаток."""

    index: int  # номер платежа (1..n)
    due_date: date
    amount: Decimal  # principal + interest
    principal: Decimal  # основной долг
    interest: Decimal  # проценты
    balance_after: Decimal  # остаток основного долга после платежа


class CreditPreviewIn(AccountingBase):
    """Параметры предпросмотра графика кредита (без создания счёта)."""

    amount: Decimal = Field(gt=0)
    interest_rate: Decimal = Field(ge=0)
    term_months: int = Field(ge=1, le=600)
    payment_type: str = "annuity"
    first_payment_date: Optional[date] = None


class CreditPreviewOut(AccountingBase):
    """Предпросмотр графика по параметрам кредита (без создания счёта)."""

    amount: Decimal
    interest_rate: Decimal
    term_months: int
    payment_type: str  # annuity | differentiated
    first_payment_date: date
    monthly_payment: Decimal  # платёж (аннуитет) / первый платёж (дифф.)
    total_interest: Decimal
    total_payment: Decimal
    schedule: list[CreditScheduleItem] = Field(default_factory=list)


class CreditPaymentOut(AccountingBase):
    """Строка графика кредита с эффективным статусом."""

    id: int
    account_id: int
    due_date: date
    amount: Decimal
    principal: Decimal
    interest: Decimal
    paid_amount: Optional[Decimal] = None  # фактически уплачено по строке
    balance_after: Decimal  # остаток основного долга после платежа
    paid: bool
    paid_date: Optional[date] = None
    # эффективный статус: paid | overdue | pending (в БД только paid/pending)
    status: str
    # early — оплачен раньше даты платежа, scheduled — в дату или позже
    paid_kind: Optional[str] = None
    transaction_id: Optional[int] = None  # перевод на основной долг
    interest_transaction_id: Optional[int] = None  # расход на проценты


class CreditPayIn(AccountingBase):
    """Оплата строк графика кредита (плановый или досрочный платёж по строкам)."""

    payment_ids: list[int] = Field(min_length=1)
    # фактическая сумма платежа банка; None — сумма выбранных строк графика
    amount: Optional[Decimal] = Field(default=None, gt=0)
    from_account_id: Optional[int] = None
    paid_date: Optional[date] = None
    comment: Optional[str] = Field(default=None, max_length=500)


class CreditPrepayIn(AccountingBase):
    """Досрочное погашение кредита суммой (пересчёт графика)."""

    amount: Decimal = Field(gt=0)
    # payment — пересчитать платёж (срок и даты те же), term — сократить срок
    strategy: CreditPrepayStrategy = "payment"
    from_account_id: Optional[int] = None
    paid_date: Optional[date] = None
    comment: Optional[str] = Field(default=None, max_length=500)


class CreditPayOut(AccountingBase):
    """Результат оплаты/досрочного погашения: операции + график после операции."""

    transaction_id: int  # перевод на основной долг (source='credit_payment')
    interest_transaction_id: Optional[int] = None  # расход на проценты
    amount: Decimal  # сумма перевода на основной долг
    principal: Decimal  # погашено основного долга
    interest: Decimal  # уплачено процентов
    # отклонение фактического платежа от плана (ушло в основной долг)
    deviation: Decimal = Field(default=Decimal("0.00"))
    schedule: list[CreditPaymentOut] = Field(default_factory=list)


class CreditUpcomingItem(AccountingBase):
    """Агрегат платежей по дате: сумма pending-платежей по всем кредитам на дату."""

    date: date
    amount: Decimal
    principal: Decimal
    interest: Decimal
    count: int
    is_overdue: bool = False


class CreditUpcomingOut(AccountingBase):
    items: list[CreditUpcomingItem] = Field(default_factory=list)
    total: Decimal = Field(default=Decimal("0.00"))
    total_interest: Decimal = Field(default=Decimal("0.00"))


class CreditDetailOut(AccountingBase):
    """Детали кредита: график, ближайшие платежи, операции."""

    account: AccountOut
    schedule: list[CreditPaymentOut] = Field(default_factory=list)
    upcoming_payments: list[CreditUpcomingItem] = Field(default_factory=list)
    operations: list[TransactionOut] = Field(default_factory=list)


# ============================================================
# БОНУСЫ / КЭШБЭК (Яндекс Пэй, Тинькофф)
# ============================================================

BonusProgram = Literal["yandex_pay", "tinkoff"]
BonusTransactionType = Literal["accrual", "redemption"]


class BonusAccountCreate(AccountingBase):
    """Привязка бонусной программы к счёту-карте."""

    account_id: int
    program: BonusProgram = "yandex_pay"
    point_value: Decimal = Field(default=Decimal("1.000"), gt=0, le=RATE_MAX)
    monthly_limit: int = Field(default=10000, ge=0, le=1000000)
    level: Optional[str] = Field(default=None, max_length=20)


class BonusAccountUpdate(AccountingBase):
    """Изменение параметров бонусной программы счёта."""

    program: Optional[BonusProgram] = None
    point_value: Optional[Decimal] = Field(default=None, gt=0, le=RATE_MAX)
    monthly_limit: Optional[int] = Field(default=None, ge=0, le=1000000)
    level: Optional[str] = Field(default=None, max_length=20)


class BonusAccountOut(AccountingBase):
    """Бонусный счёт: параметры программы и срез текущего месяца."""

    id: int
    account_id: int
    program: str
    points_balance: int
    point_value: Decimal
    monthly_limit: int
    level: Optional[str] = None
    accrued_this_month: int = 0  # начислено баллов за текущий месяц
    limit_left: int = 0  # остаток лимита начисления
    redeemed_rub_this_month: Decimal = Field(default=Decimal("0.00"))
    reverse_limit_left: Decimal = Field(default=Decimal("10000.00"))


class BonusCategoryIn(AccountingBase):
    """Категория кэшбэка на месяц со ставкой в процентах."""

    category_id: int
    rate: Decimal = Field(gt=0, le=Decimal("100"))


class BonusCategoriesSetIn(AccountingBase):
    """Набор категорий кэшбэка на календарный месяц (заменяет прежний).

    ``base_rate`` — базовая ставка «Все покупки» месяца (``category_id IS NULL``
    в ``acc_bonus_categories``): fallback для категорий без своей ставки, не
    суммируется со ставкой категории. ``None`` (или поле не передано) — снять
    базовую ставку месяца.
    """

    month: int = Field(ge=1, le=12)
    year: int = Field(ge=2000, le=2100)
    categories: list[BonusCategoryIn] = Field(default_factory=list)
    base_rate: Optional[Decimal] = Field(default=None, gt=0, le=Decimal("100"))


class BonusCategoryOut(AccountingBase):
    """Выбранная категория кэшбэка месяца (с названием/иконкой категории)."""

    id: int
    category_id: int
    category_name: Optional[str] = None
    category_icon: Optional[str] = None
    category_color: Optional[str] = None
    rate: Decimal
    month: int
    year: int


class CategoryMccIn(AccountingBase):
    """Привязка MCC-кода к категории (для гибридного определения категории)."""

    category_id: int
    mcc: str

    @field_validator("mcc")
    @classmethod
    def _mcc_required(cls, v: str) -> str:
        cleaned = _clean_mcc(v)
        if cleaned is None:
            raise ValueError("Укажите MCC из 4 цифр")
        return cleaned


class CategoryMccOut(AccountingBase):
    """Связка «MCC → категория» пользователя."""

    id: int
    category_id: int
    mcc: str


class BonusExcludedMccIn(AccountingBase):
    """Добавление MCC в список исключений из кэшбэка."""

    mcc: str

    @field_validator("mcc")
    @classmethod
    def _mcc_required(cls, v: str) -> str:
        cleaned = _clean_mcc(v)
        if cleaned is None:
            raise ValueError("Укажите MCC из 4 цифр")
        return cleaned


class BonusExcludedMccOut(AccountingBase):
    """Исключённый из кэшбэка MCC-код."""

    id: int
    mcc: str


class BonusTransactionOut(AccountingBase):
    """Запись истории баллов: начисление, списание или корректировка баланса."""

    id: int
    bonus_account_id: int
    transaction_id: Optional[int] = None
    type: str  # accrual | redemption | adjustment
    points: int  # для adjustment — знаковое (+N / −N)
    rate: Optional[Decimal] = None
    source: Optional[str] = None  # manual | import | bank_api | discount | reverse_cashback
    comment: Optional[str] = None
    date: date
    created_at: Optional[datetime] = None


class BonusSpendIn(AccountingBase):
    """Оплата покупки баллами: деньги + баллы (скидка)."""

    account_id: int
    category_id: int
    money: Decimal = Field(ge=0)  # сумма деньгами (может быть 0)
    points: int = Field(gt=0)  # сколько баллов списать
    occurred_at: Optional[datetime] = None
    comment: Optional[str] = Field(default=None, max_length=500)
    mcc: Optional[str] = None

    @field_validator("mcc")
    @classmethod
    def _mcc_clean(cls, v: Optional[str]) -> Optional[str]:
        return _clean_mcc(v)


class BonusSpendOut(AccountingBase):
    """Результат оплаты баллами: расход + запись списания + новые балансы."""

    transaction: TransactionOut
    bonus_transaction: BonusTransactionOut
    rub: Decimal  # скидка в рублях, которую дали баллы
    points_balance: int


class BonusAdjustIn(AccountingBase):
    """Ручная корректировка баланса баллов (начальный баланс / правка)."""

    points: int  # +N — добавить, −N — списать; 0 недопустим
    comment: Optional[str] = Field(default=None, max_length=500)
    # Поле названо ``record_date``, а не ``date``: имя ``date`` совпадает с типом
    # и в теле класса перекрывает его (PEP 649 — отложенные аннотации), из-за
    # чего аннотация резолвится в собственный атрибут класса. В JSON — ``date``.
    record_date: Optional[date] = Field(default=None, alias="date")

    @field_validator("points")
    @classmethod
    def _points_not_zero(cls, v: int) -> int:
        if v == 0:
            raise ValueError("Корректировка на 0 баллов бессмысленна")
        return v

    @field_validator("comment")
    @classmethod
    def _comment_clean(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class BonusAdjustOut(AccountingBase):
    """Результат корректировки баланса: запись истории + новый баланс."""

    bonus_transaction: BonusTransactionOut
    points_balance: int


class ReverseCashbackIn(AccountingBase):
    """Реверсивный кэшбэк: вывод кэшбэка деньгами за покупку (<= 30 дней)."""

    transaction_id: int  # покупка (expense на счёте с бонусной программой)
    occurred_at: Optional[datetime] = None  # дата зачисления (по умолчанию — сейчас)
    comment: Optional[str] = Field(default=None, max_length=500)


class ReverseCashbackOut(AccountingBase):
    """Результат вывода кэшбэка: доход + запись списания + новые балансы."""

    transaction: TransactionOut  # income с source='bonus_redemption'
    bonus_transaction: BonusTransactionOut
    points: int
    rub: Decimal
    points_balance: int


class BonusDetailOut(AccountingBase):
    """Детали бонусной программы счёта: баланс, лимиты, категории, история."""

    account_id: int
    program: str
    points_balance: int
    point_value: Decimal
    monthly_limit: int
    level: Optional[str] = None
    month: int
    year: int
    accrued_this_month: int = 0
    limit_left: int = 0
    redeemed_rub_this_month: Decimal = Field(default=Decimal("0.00"))
    reverse_limit_left: Decimal = Field(default=Decimal("10000.00"))
    categories: list[BonusCategoryOut] = Field(default_factory=list)
    base_rate: Optional[Decimal] = None  # «Все покупки» месяца (category_id IS NULL)
    history: list[BonusTransactionOut] = Field(default_factory=list)
