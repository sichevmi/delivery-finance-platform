"""HTTP-роутер подсистемы «Домашняя бухгалтерия».

Все эндпоинты требуют JWT (``get_current_user``) и работают только с
данными текущего пользователя. Префикс: ``/api/v1/accounting``.
"""

import logging
from datetime import date
from typing import Optional

from app.core.database import get_db
from app.modules.accounting import cashback, credit, schemas, services, split
from app.modules.users.dependencies import get_current_user
from app.modules.users.models import User
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/accounting", tags=["accounting"])


# ============================================================
# СЧЕТА
# ============================================================


@router.get("/accounts", response_model=list[schemas.AccountOut])
def get_accounts(
    includeArchived: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return services.list_accounts(db, current_user.id, include_archived=includeArchived)


@router.post("/accounts", response_model=schemas.AccountOut, status_code=201)
def create_account(
    data: schemas.AccountCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return services.create_account(db, current_user.id, data)


@router.patch("/accounts/{account_id}", response_model=schemas.AccountOut)
def update_account(
    account_id: int,
    data: schemas.AccountUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return services.update_account(db, current_user.id, account_id, data)


@router.delete("/accounts/{account_id}", status_code=204)
def delete_account(
    account_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    services.delete_account(db, current_user.id, account_id)


# ============================================================
# КАТЕГОРИИ
# ============================================================


@router.get("/categories", response_model=list[schemas.CategoryOut])
def get_categories(
    kind: Optional[schemas.Kind] = Query(default=None),
    includeArchived: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return services.list_categories(
        db, current_user.id, kind=kind, include_archived=includeArchived
    )


@router.post("/categories", response_model=schemas.CategoryOut, status_code=201)
def create_category(
    data: schemas.CategoryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return services.create_category(db, current_user.id, data)


@router.patch("/categories/{category_id}", response_model=schemas.CategoryOut)
def update_category(
    category_id: int,
    data: schemas.CategoryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return services.update_category(db, current_user.id, category_id, data)


@router.delete("/categories/{category_id}", status_code=204)
def delete_category(
    category_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    services.delete_category(db, current_user.id, category_id)


# ============================================================
# ОПЕРАЦИИ
# ============================================================


@router.get("/transactions", response_model=schemas.TransactionListOut)
def get_transactions(
    dateFrom: Optional[date] = Query(default=None),
    dateTo: Optional[date] = Query(default=None),
    kind: Optional[schemas.TransactionKind] = Query(default=None),
    categoryId: Optional[int] = Query(default=None),
    accountId: Optional[int] = Query(default=None),
    source: Optional[schemas.TransactionSource] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=200),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return services.list_transactions(
        db,
        current_user.id,
        date_from=dateFrom,
        date_to=dateTo,
        kind=kind,
        category_id=categoryId,
        account_id=accountId,
        q=q,
        source=source,
        limit=limit,
        offset=offset,
    )


@router.post("/transactions", response_model=schemas.TransactionOut, status_code=201)
def create_transaction(
    data: schemas.TransactionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return services.create_transaction(db, current_user.id, data)


@router.post("/transfers", response_model=schemas.TransactionOut, status_code=201)
def create_transfer(
    data: schemas.TransferCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return services.create_transfer(db, current_user.id, data)


@router.get("/transactions/{transaction_id}", response_model=schemas.TransactionOut)
def get_transaction(
    transaction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return services.get_transaction(db, current_user.id, transaction_id)


@router.patch("/transactions/{transaction_id}", response_model=schemas.TransactionOut)
def update_transaction(
    transaction_id: int,
    data: schemas.TransactionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return services.update_transaction(db, current_user.id, transaction_id, data)


@router.delete("/transactions/{transaction_id}", status_code=204)
def delete_transaction(
    transaction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    services.delete_transaction(db, current_user.id, transaction_id)


# ============================================================
# ОТЧЁТЫ
# ============================================================


@router.get("/reports/summary", response_model=schemas.ReportSummaryOut)
def get_report_summary(
    dateFrom: Optional[date] = Query(default=None),
    dateTo: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return services.report_summary(db, current_user.id, date_from=dateFrom, date_to=dateTo)


@router.get("/reports/by-category", response_model=schemas.CategoryReportOut)
def get_report_by_category(
    kind: schemas.Kind = Query(default="expense"),
    dateFrom: Optional[date] = Query(default=None),
    dateTo: Optional[date] = Query(default=None),
    level: schemas.CategoryReportLevel = Query(default="all"),
    rootId: Optional[int] = Query(default=None, ge=1),
    includeChildren: bool = Query(default=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return services.report_by_category(
        db,
        current_user.id,
        kind=kind,
        date_from=dateFrom,
        date_to=dateTo,
        level=level,
        root_id=rootId,
        include_children=includeChildren,
    )


@router.get("/reports/monthly", response_model=schemas.MonthlyReportOut)
def get_report_monthly(
    year: int = Query(..., ge=2000, le=2100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return services.report_monthly(db, current_user.id, year)


@router.get("/reports/daily", response_model=schemas.DailyReportOut)
def get_report_daily(
    kind: schemas.Kind = Query(default="expense"),
    dateFrom: Optional[date] = Query(default=None),
    dateTo: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return services.report_daily(db, current_user.id, kind=kind, date_from=dateFrom, date_to=dateTo)


# ============================================================
# СПЛИТ (кредитная карта с лимитом и графиком платежей)
# ============================================================


@router.post("/split/preview", response_model=schemas.SplitPreviewOut)
def preview_split(
    data: schemas.SplitPreviewIn,
    current_user: User = Depends(get_current_user),
):
    """Предпросмотр графика платежей (чистая логика, без БД)."""
    return split.preview_schedule(
        amount=data.amount,
        term_months=data.term_months,
        frequency=data.frequency,
        purchase_date=data.purchase_date,
        first_payment_date=data.first_payment_date,
    )


@router.post("/split/purchases", response_model=schemas.SplitPurchaseOut, status_code=201)
def create_split_purchase(
    data: schemas.SplitPurchaseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return split.create_purchase(db, current_user.id, data)


@router.get("/split/purchases", response_model=list[schemas.SplitPurchaseOut])
def get_split_purchases(
    accountId: Optional[int] = Query(default=None),
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return split.list_purchases(db, current_user.id, account_id=accountId, status=status)


@router.delete("/split/purchases/{purchase_id}", status_code=204)
def delete_split_purchase(
    purchase_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    split.delete_purchase(db, current_user.id, purchase_id)


@router.post("/split/purchases/{purchase_id}/prepay", response_model=schemas.SplitPayOut)
def prepay_split_purchase(
    purchase_id: int,
    data: schemas.SplitPrepayIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Досрочное погашение покупки: ``recalc`` (пересчёт будущих) или ``credit_next``."""
    return split.prepay_purchase(db, current_user.id, purchase_id, data)


@router.post("/split/payments/pay", response_model=schemas.SplitPayOut)
def pay_split_payments(
    data: schemas.SplitPayIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Оплата строк графика (плановый платёж или оплата раньше даты)."""
    return split.pay_payments(db, current_user.id, data)


@router.get("/split/upcoming", response_model=schemas.SplitUpcomingOut)
def get_split_upcoming(
    accountId: Optional[int] = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """«Ближайшие платежи» — pending-платежи, агрегированные по дате."""
    return split.upcoming(db, current_user.id, account_id=accountId, limit=limit)


# ============================================================
# КРЕДИТНАЯ КАРТА (грейс, выписка 8-е, платёж 1-е, лимит переводов)
# ============================================================


@router.get("/credit-card/{account_id}", response_model=schemas.CreditCardDetailOut)
def get_credit_card_detail(
    account_id: int,
    today: Optional[date] = Query(default=None, description="Дата расчёта (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Детали кредитной карты: расчётный месяц (8–7), выписки, траты, платежи."""
    return services.get_credit_card_detail(db, current_user.id, account_id, today=today)


# ============================================================
# КРЕДИТ (аннуитет / дифференцированные платежи, график, досрочка)
# ============================================================


@router.post("/credit/preview", response_model=schemas.CreditPreviewOut)
def preview_credit(
    data: schemas.CreditPreviewIn,
    current_user: User = Depends(get_current_user),
):
    """Предпросмотр графика платежей по параметрам кредита (без БД)."""
    first_payment_date = data.first_payment_date or credit.add_months(date.today(), 1)
    try:
        return schemas.CreditPreviewOut.model_validate(
            credit.preview(
                data.amount,
                data.interest_rate,
                data.term_months,
                first_payment_date,
                data.payment_type,
            )
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/credit/upcoming", response_model=schemas.CreditUpcomingOut)
def get_credit_upcoming(
    accountId: Optional[int] = Query(default=None),
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """«Ближайшие платежи по кредитам» — pending-строки, агрегированные по дате."""
    return credit.upcoming(db, current_user.id, account_id=accountId, limit=limit)


@router.get("/credit/{account_id}", response_model=schemas.CreditDetailOut)
def get_credit_detail(
    account_id: int,
    today: Optional[date] = Query(default=None, description="Дата расчёта (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Детали кредита: график платежей, ближайшие платежи, операции."""
    return credit.credit_detail(db, current_user.id, account_id, today=today)


@router.post("/credit/{account_id}/pay", response_model=schemas.CreditPayOut)
def pay_credit(
    account_id: int,
    data: schemas.CreditPayIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Оплата строк графика: перевод основного долга + расход на проценты.

    Фактическая сумма платежа (``amount``) может отличаться от плана —
    отклонение уходит в основной долг неоплаченных строк.
    """
    return credit.pay(
        db,
        current_user.id,
        account_id,
        payment_ids=data.payment_ids,
        from_account_id=data.from_account_id,
        paid_date=data.paid_date,
        comment=data.comment,
        amount=data.amount,
    )


@router.post("/credit/{account_id}/prepay", response_model=schemas.CreditPayOut)
def prepay_credit(
    account_id: int,
    data: schemas.CreditPrepayIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Досрочное погашение суммой: остаток основного долга и пересчёт графика."""
    return credit.prepay(
        db,
        current_user.id,
        account_id,
        data.amount,
        strategy=data.strategy,
        from_account_id=data.from_account_id,
        paid_date=data.paid_date,
        comment=data.comment,
    )


# ============================================================
# БОНУСЫ / КЭШБЭК (Яндекс Пэй, Тинькофф)
# ============================================================


@router.post("/bonus/accounts", response_model=schemas.BonusAccountOut, status_code=201)
def create_bonus_account(
    data: schemas.BonusAccountCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Привязка бонусной программы к счёту-карте."""
    return cashback.create_bonus_account(db, current_user.id, data)


@router.patch("/bonus/accounts/{account_id}", response_model=schemas.BonusAccountOut)
def update_bonus_account(
    account_id: int,
    data: schemas.BonusAccountUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Изменение параметров бонусной программы счёта."""
    return cashback.update_bonus_account(db, current_user.id, account_id, data)


@router.delete("/bonus/accounts/{account_id}", status_code=204)
def delete_bonus_account(
    account_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Отвязка бонусной программы от счёта (история баллов удаляется)."""
    cashback.delete_bonus_account(db, current_user.id, account_id)


@router.get("/bonus/accounts/{account_id}", response_model=schemas.BonusDetailOut)
def get_bonus_detail(
    account_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Детали бонусной программы: баланс, лимиты месяца, категории, история."""
    return cashback.bonus_detail(db, current_user.id, account_id)


@router.get(
    "/bonus/accounts/{account_id}/categories",
    response_model=list[schemas.BonusCategoryOut],
)
def get_bonus_categories(
    account_id: int,
    month: Optional[int] = Query(default=None, ge=1, le=12),
    year: Optional[int] = Query(default=None, ge=2000, le=2100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Категории кэшбэка счёта на месяц (по умолчанию — текущий)."""
    return cashback.list_bonus_categories(db, current_user.id, account_id, month=month, year=year)


@router.put(
    "/bonus/accounts/{account_id}/categories",
    response_model=list[schemas.BonusCategoryOut],
)
def set_bonus_categories(
    account_id: int,
    data: schemas.BonusCategoriesSetIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Задать категории кэшбэка на календарный месяц (заменяет прежние)."""
    return cashback.set_bonus_categories(db, current_user.id, account_id, data)


@router.post(
    "/bonus/accounts/{account_id}/spend",
    response_model=schemas.BonusSpendOut,
    status_code=201,
)
def spend_bonus(
    account_id: int,
    data: schemas.BonusSpendIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Оплата покупки баллами: деньги + баллы (скидка), кэшбэк не начисляется."""
    if data.account_id != account_id:
        raise HTTPException(status_code=400, detail="Счёт не совпадает с путём запроса")
    return cashback.spend_bonus(db, current_user.id, data)


@router.post(
    "/bonus/accounts/{account_id}/adjust",
    response_model=schemas.BonusAdjustOut,
    status_code=201,
)
def adjust_bonus_balance(
    account_id: int,
    data: schemas.BonusAdjustIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Корректировка баланса баллов (начальный баланс/правка; лимит месяца не применяется)."""
    return cashback.adjust_balance(db, current_user.id, account_id, data)


@router.post(
    "/bonus/reverse-cashback",
    response_model=schemas.ReverseCashbackOut,
    status_code=201,
)
def reverse_cashback(
    data: schemas.ReverseCashbackIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Реверсивный кэшбэк: вывод начисленного за покупку кэшбэка деньгами."""
    return cashback.reverse_cashback(db, current_user.id, data)


@router.get("/bonus/category-mcc", response_model=list[schemas.CategoryMccOut])
def get_category_mcc(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Связки «MCC → категория» пользователя."""
    return cashback.list_category_mcc(db, current_user.id)


@router.post("/bonus/category-mcc", response_model=schemas.CategoryMccOut, status_code=201)
def set_category_mcc(
    data: schemas.CategoryMccIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Привязка MCC к категории (для MCC с маппингом — смена категории)."""
    return cashback.set_category_mcc(db, current_user.id, data)


@router.delete("/bonus/category-mcc/{mcc}", status_code=204)
def delete_category_mcc(
    mcc: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Удаление связки MCC → категория."""
    cashback.delete_category_mcc(db, current_user.id, mcc)


@router.get("/bonus/excluded-mcc", response_model=list[schemas.BonusExcludedMccOut])
def get_excluded_mcc(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """MCC-коды, исключённые из начисления кэшбэка."""
    return cashback.list_excluded_mcc(db, current_user.id)


@router.post("/bonus/excluded-mcc", response_model=schemas.BonusExcludedMccOut, status_code=201)
def add_excluded_mcc(
    data: schemas.BonusExcludedMccIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Добавление MCC в список исключений из кэшбэка."""
    return cashback.add_excluded_mcc(db, current_user.id, data)


@router.delete("/bonus/excluded-mcc/{mcc}", status_code=204)
def delete_excluded_mcc(
    mcc: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Удаление MCC из списка исключений."""
    cashback.delete_excluded_mcc(db, current_user.id, mcc)
