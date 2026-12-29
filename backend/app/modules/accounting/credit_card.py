"""«Кредитная карта» — льготный период (грейс), выписка и лимит переводов.

Чистая логика (без БД): календарь выписки/платежа, грейс в днях, распределение
погашений по выпискам (FIFO), статусы выписок, лимит переводов за расчётный
месяц. Сервисный слой (агрегаты по операциям, эндпоинт) — в ``services.py``
и ``router.py``.

Правила:

* расчётный месяц — с 8-го числа (включительно) по 7-е следующего месяца;
* выписка формируется 8-го числа (в неё попадают операции расчётного месяца
  ``8 … 7``); дата платежа по выписке — 1-е число следующего месяца;
* грейс — от даты операции до даты платежа её выписки: операция 8-го числа
  первого дня расчётного месяца даёт ~55 дней, 7-го (последний день) — ~25;
* под грейс попадают покупки (``expense``) и переводы С карты
  (``kind='transfer'``, ``account_id=credit_card``); перевод НА карту
  (``to_account_id=credit_card``) — погашение, уменьшает долг;
* погашения распределяются по выпискам FIFO (сначала самые ранние);
* статус выписки: ``paid`` — погашена полностью, ``pending`` — ждёт платежа
  (срок не наступил), ``burned`` — срок платежа прошёл, а долг выписки не был
  погашен в срок (проценты вне грейса не считаем — только флаг);
* лимит переводов — сумма переводов С карты за расчётный месяц (8–7);
  превышение лимита допустимо (операции не блокируются), прогресс > 100%.
"""

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Iterable, Optional, Sequence, Union

PENNY = Decimal("0.01")
ZERO = Decimal("0.00")

# Фиксированные дни: выписка 8-го, платёж 1-го (согласовано с продуктом).
STATEMENT_DAY = 8
PAYMENT_DAY = 1
DEFAULT_GRACE_DAYS = 55

# Статусы выписки.
PAID = "paid"
PENDING = "pending"
BURNED = "burned"


# ============================================================
# ДАТЫ
# ============================================================


def _add_months(day: date, months: int) -> date:
    """Дата через ``months`` месяцев с сохранением числа (clamp по длине месяца)."""
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


def period_start(day: date) -> date:
    """Начало расчётного месяца (8-е число), в который попадает ``day``."""
    if day.day >= STATEMENT_DAY:
        return day.replace(day=STATEMENT_DAY)
    return _add_months(day.replace(day=STATEMENT_DAY), -1)


def period_bounds(day: date) -> tuple[date, date]:
    """Границы расчётного месяца (8–7) включительно: ``(начало, конец)``."""
    start = period_start(day)
    end = _add_months(start, 1) - timedelta(days=1)
    return start, end


def statement_for_operation(occurred_on: date) -> date:
    """Выписка (8-е), в которую попадёт операция от ``occurred_on``.

    Операции расчётного месяца ``8 … 7`` попадают в выписку 8-го числа
    следующего за началом месяца.
    """
    return _add_months(period_start(occurred_on), 1)


def payment_due_date(statement_date: date) -> date:
    """Дата платежа по выписке — 1-е число следующего месяца."""
    return _add_months(statement_date.replace(day=1), 1)


def last_statement_date(day: date) -> date:
    """Последняя сформированная выписка (8-е) на дату ``day`` (включительно)."""
    if day.day >= STATEMENT_DAY:
        return day.replace(day=STATEMENT_DAY)
    return _add_months(day.replace(day=STATEMENT_DAY), -1)


def next_statement_date(day: date) -> date:
    """Следующая выписка (8-е) строго после ``day``."""
    return _add_months(last_statement_date(day), 1)


def next_payment_date(day: date) -> date:
    """Ближайшая дата платежа (1-е) с учётом уже прошедших сроков."""
    due = payment_due_date(last_statement_date(day))
    if due >= day:
        return due
    return payment_due_date(next_statement_date(day))


def grace_days(occurred_on: date) -> int:
    """Сколько дней грейса от операции до даты платежа её выписки."""
    return (payment_due_date(statement_for_operation(occurred_on)) - occurred_on).days


# ============================================================
# СУММЫ
# ============================================================


def _to_decimal(value) -> Decimal:
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _quantize(value: Decimal) -> Decimal:
    return _to_decimal(value).quantize(PENNY)


# ============================================================
# ВЫПИСКИ И ГРЕЙС
# ============================================================


@dataclass(frozen=True)
class CreditEntry:
    """Движение по кредитной карте: трата (покупка/перевод с карты) или погашение.

    ``occurred_on`` — дата операции; ``amount`` — положительная сумма.
    """

    occurred_on: date
    amount: Union[Decimal, float, int, str]


@dataclass(frozen=True)
class StatementInfo:
    """Итог по выписке: начислено, погашено, остаток и статус."""

    statement_date: date
    payment_due_date: date
    charged: Decimal
    repaid: Decimal
    repaid_on_time: Decimal
    outstanding: Decimal
    status: str


@dataclass(frozen=True)
class CreditSnapshot:
    """Сводка по кредитной карте на дату ``today``."""

    debt: Decimal
    statements: list[StatementInfo] = field(default_factory=list)
    grace_burned: bool = False
    next_payment_due_date: Optional[date] = None
    next_payment_amount: Decimal = ZERO
    grace_days_left: Optional[int] = None


def compute_statements(
    charges: Iterable[CreditEntry],
    repayments: Iterable[CreditEntry],
    today: date,
) -> list[StatementInfo]:
    """Раскладывает траты по выпискам и гасит их погашениями FIFO.

    Погашение применяется к самой ранней выписке с остатком (в хронологическом
    порядке самих погашений). Погашение, пришедшее не позже даты платежа
    выписки, считается своевременным (``repaid_on_time``); иначе выписка
    помечается ``burned`` — грейс сгорел.
    """
    charged_by_statement: dict[date, Decimal] = {}
    for entry in charges:
        key = statement_for_operation(entry.occurred_on)
        charged_by_statement[key] = charged_by_statement.get(key, ZERO) + _to_decimal(entry.amount)

    statements = sorted(charged_by_statement)
    outstanding = [charged_by_statement[item] for item in statements]
    repaid = [ZERO] * len(statements)
    repaid_on_time = [ZERO] * len(statements)

    for entry in sorted(repayments, key=lambda item: item.occurred_on):
        left = _quantize(entry.amount)
        if left <= ZERO:
            continue
        for idx, statement_date in enumerate(statements):
            if left <= ZERO:
                break
            if outstanding[idx] <= ZERO:
                continue
            applied = min(left, outstanding[idx])
            outstanding[idx] -= applied
            repaid[idx] += applied
            if entry.occurred_on <= payment_due_date(statement_date):
                repaid_on_time[idx] += applied
            left -= applied

    result: list[StatementInfo] = []
    for idx, statement_date in enumerate(statements):
        due = payment_due_date(statement_date)
        charged = _quantize(charged_by_statement[statement_date])
        out = _quantize(outstanding[idx])
        on_time = _quantize(repaid_on_time[idx])
        if due < today and on_time < charged:
            status = BURNED
        elif out <= ZERO:
            status = PAID
        else:
            status = PENDING
        result.append(
            StatementInfo(
                statement_date=statement_date,
                payment_due_date=due,
                charged=charged,
                repaid=_quantize(repaid[idx]),
                repaid_on_time=on_time,
                outstanding=out,
                status=status,
            )
        )
    return result


def credit_snapshot(
    charges: Iterable[CreditEntry],
    repayments: Iterable[CreditEntry],
    today: date,
) -> CreditSnapshot:
    """Сводка по карте: полный долг, выписки, флаг «грейс сгорел», ближайший платёж."""
    statements = compute_statements(charges, repayments, today)
    charged_total = sum((item.charged for item in statements), ZERO)
    repaid_total = sum((item.repaid for item in statements), ZERO)
    debt = _quantize(max(ZERO, charged_total - repaid_total))

    unpaid = [item for item in statements if item.outstanding > ZERO]
    future = [item for item in unpaid if item.payment_due_date >= today]
    if future:
        due = min(item.payment_due_date for item in future)
    else:
        due = next_payment_date(today)
    amount = _quantize(
        sum((item.outstanding for item in unpaid if item.payment_due_date <= due), ZERO)
    )
    return CreditSnapshot(
        debt=debt,
        statements=statements,
        grace_burned=any(item.status == BURNED for item in statements),
        next_payment_due_date=due,
        next_payment_amount=amount,
        grace_days_left=(due - today).days,
    )


def credit_available(credit_limit: Optional[Decimal], debt: Decimal) -> Optional[Decimal]:
    """Доступный лимит: ``credit_limit - debt`` (может быть отрицательным)."""
    if credit_limit is None:
        return None
    return _quantize(_to_decimal(credit_limit) - _to_decimal(debt))


# ============================================================
# ЛИМИТ ПЕРЕВОДОВ ЗА РАСЧЁТНЫЙ МЕСЯЦ
# ============================================================


def transfer_limit_state(
    transfers: Sequence[CreditEntry], limit: Optional[Decimal], today: date
) -> tuple[Decimal, Optional[Decimal], Optional[float]]:
    """Потрачено на переводы за расчётный месяц (8–7) и остаток лимита.

    Возвращает ``(spent, remaining, progress)``. ``remaining``/``progress`` —
    ``None``, если лимит не задан. Превышение лимита не ошибка: ``remaining``
    упирается в 0, ``progress`` может быть больше 100.
    """
    start, end = period_bounds(today)
    spent = _quantize(
        sum(
            (_to_decimal(item.amount) for item in transfers if start <= item.occurred_on <= end),
            ZERO,
        )
    )
    if limit is None:
        return spent, None, None
    limit_value = _quantize(limit)
    remaining = _quantize(max(ZERO, limit_value - spent))
    progress = float(spent / limit_value * 100) if limit_value > ZERO else None
    return spent, remaining, progress
