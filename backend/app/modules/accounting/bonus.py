"""Бонусы/кэшбэк (Яндекс Пэй, Тинькофф) — чистая логика без БД.

Модуль не знает про SQLAlchemy: сервисный слой (``services.py``) собирает
данные из БД и вызывает функции отсюда, тесты проверяют правила напрямую.

Правила:

* категория кэшбэка определяется гибридно: по MCC (``acc_category_mcc``) —
  приоритет; если MCC в списке исключений (``acc_bonus_excluded_mcc``) —
  кэшбэка нет совсем; если MCC неизвестен или не задан — fallback на
  категорию самой операции;
* ставка берётся из выбранных категорий кэшбэка на календарный месяц
  (``acc_bonus_categories``: одна ставка на категорию в месяц);
* начисление: ``floor(amount * rate / 100)`` баллов (дробная часть
  отбрасывается);
* лимит начисления — ``monthly_limit`` баллов за календарный месяц (10 000 по
  умолчанию): начисляется только остаток лимита (частичное начисление);
* балл стоит ``point_value`` рублей (по умолчанию 1 балл = 1 ₽);
* списание (скидка): сумма покупки = деньги + баллы * point_value; баллы
  списываются с баланса, кэшбэк на такую покупку не начисляется;
* реверсивный кэшбэк: покупка не старше 30 дней, вывод баллов деньгами не
  более 10 000 ₽ за календарный месяц (лимит — на сумму вывода).
"""

import calendar
from datetime import date
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal
from typing import Mapping, Optional, Sequence, Tuple, Union

# Программы лояльности.
YANDEX_PAY = "yandex_pay"
TINKOFF = "tinkoff"
PROGRAMS = (YANDEX_PAY, TINKOFF)

# Экономика по умолчанию.
DEFAULT_POINT_VALUE = Decimal("1.000")  # 1 балл = 1 ₽
DEFAULT_MONTHLY_LIMIT = 10000  # баллов в календарный месяц
REVERSE_LIMIT = Decimal("10000.00")  # ₽ в календарный месяц
REVERSE_MAX_AGE_DAYS = 30

# Причины выбора/отказа категории кэшбэка (``resolve_category``).
REASON_MCC_MAPPED = "mcc_mapped"  # MCC найден в маппинге
REASON_MCC_EXCLUDED = "mcc_excluded"  # MCC в списке исключений
REASON_FALLBACK_CATEGORY = "fallback_category"  # ставка — по категории операции
REASON_NO_CATEGORY = "no_category"  # ни MCC, ни категории — кэшбэка нет

HUNDRED = Decimal("100")
ZERO = Decimal("0.00")

__all__ = [
    "YANDEX_PAY",
    "TINKOFF",
    "PROGRAMS",
    "DEFAULT_POINT_VALUE",
    "DEFAULT_MONTHLY_LIMIT",
    "REVERSE_LIMIT",
    "REVERSE_MAX_AGE_DAYS",
    "REASON_MCC_MAPPED",
    "REASON_MCC_EXCLUDED",
    "REASON_FALLBACK_CATEGORY",
    "REASON_NO_CATEGORY",
    "normalize_mcc",
    "month_bounds",
    "resolve_category",
    "find_rate",
    "compute_points",
    "apply_monthly_limit",
    "points_to_rub",
    "discount_total",
    "can_spend",
    "reverse_cashback_points",
    "purchase_age_days",
    "is_reversible",
    "reverse_left",
    "can_reverse",
]


# ============================================================
# MCC И КАЛЕНДАРЬ
# ============================================================


def normalize_mcc(value: Optional[str]) -> Optional[str]:
    """Возвращает MCC из 4 цифр или ``None``, если значения нет/оно некорректно."""
    if value is None:
        return None
    text = str(value).strip()
    if len(text) == 4 and text.isdigit():
        return text
    return None


def month_bounds(day: date) -> Tuple[date, date]:
    """Границы календарного месяца (первое и последнее число) для ``day``."""
    last_day = calendar.monthrange(day.year, day.month)[1]
    return date(day.year, day.month, 1), date(day.year, day.month, last_day)


def _to_decimal(value: Union[Decimal, int, str]) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


# ============================================================
# КАТЕГОРИЯ И СТАВКА КЭШБЭКА
# ============================================================


def resolve_category(
    mcc: Optional[str],
    category_id: Optional[int],
    mcc_to_category: Mapping[str, int],
    excluded_mcc: Sequence[str],
) -> Tuple[Optional[int], str]:
    """Определяет категорию для ставки кэшбэка и причину решения.

    Приоритет: исключённый MCC → кэшбэка нет; MCC найден в маппинге → его
    категория; иначе (MCC нет или он неизвестен) → категория операции.
    """
    code = normalize_mcc(mcc)
    if code is not None:
        if code in set(excluded_mcc):
            return None, REASON_MCC_EXCLUDED
        mapped = mcc_to_category.get(code)
        if mapped is not None:
            return mapped, REASON_MCC_MAPPED
    if category_id is not None:
        return category_id, REASON_FALLBACK_CATEGORY
    return None, REASON_NO_CATEGORY


def find_rate(
    rates: Mapping[int, Union[Decimal, int, str]],
    category_id: Optional[int],
) -> Optional[Decimal]:
    """Ставка кэшбэка (%) для категории на месяц или ``None``, если не выбрана."""
    if category_id is None:
        return None
    rate = rates.get(category_id)
    if rate is None:
        return None
    return _to_decimal(rate)


# ============================================================
# НАЧИСЛЕНИЕ БАЛЛОВ
# ============================================================


def compute_points(
    amount: Union[Decimal, int, str],
    rate: Optional[Union[Decimal, int, str]],
) -> int:
    """Баллы за покупку: ``floor(amount * rate / 100)`` (0 без ставки)."""
    if rate is None:
        return 0
    rate_value = _to_decimal(rate)
    if rate_value <= 0:
        return 0
    amount_value = _to_decimal(amount)
    if amount_value <= 0:
        return 0
    points = (amount_value * rate_value / HUNDRED).to_integral_value(rounding=ROUND_FLOOR)
    return int(points)


def apply_monthly_limit(points: int, used: int, limit: int) -> int:
    """Сколько баллов реально начислить с учётом остатка месячного лимита."""
    if points <= 0:
        return 0
    left = limit - used
    if left <= 0:
        return 0
    return min(points, left)


# ============================================================
# БАЛЛЫ ↔ РУБЛИ, СПИСАНИЕ (СКИДКА)
# ============================================================


def points_to_rub(
    points: int,
    point_value: Union[Decimal, int, str] = DEFAULT_POINT_VALUE,
) -> Decimal:
    """Стоимость баллов в рублях (½ копейки округляется вверх)."""
    if points <= 0:
        return ZERO
    value = _to_decimal(point_value) * Decimal(points)
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def discount_total(
    money: Union[Decimal, int, str],
    points: int,
    point_value: Union[Decimal, int, str] = DEFAULT_POINT_VALUE,
) -> Decimal:
    """Итоговая сумма покупки при оплате баллами: деньги + баллы в рублях."""
    total = _to_decimal(money) + points_to_rub(points, point_value)
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def can_spend(balance: int, points: int) -> bool:
    """Хватает ли баллов на списание (списывать можно только положительное)."""
    return points > 0 and points <= balance


# ============================================================
# РЕВЕРСИВНЫЙ КЭШБЭК (ВЫВОД БАЛЛОВ ДЕНЬГАМИ)
# ============================================================


def reverse_cashback_points(
    amount: Union[Decimal, int, str],
    rate: Optional[Union[Decimal, int, str]],
) -> int:
    """Баллы к выводу за покупку: тот же расчёт, что и при начислении."""
    return compute_points(amount, rate)


def purchase_age_days(purchase_date: date, today: date) -> int:
    """Возраст покупки в днях (отрицательный — покупка из будущего)."""
    return (today - purchase_date).days


def is_reversible(
    purchase_date: date,
    today: date,
    max_age_days: int = REVERSE_MAX_AGE_DAYS,
) -> bool:
    """Можно ли вывести кэшбэк за покупку: не старше 30 дней и не из будущего."""
    age = purchase_age_days(purchase_date, today)
    return 0 <= age <= max_age_days


def reverse_left(
    used_rub: Union[Decimal, int, str],
    limit: Union[Decimal, int, str] = REVERSE_LIMIT,
) -> Decimal:
    """Остаток лимита вывода кэшбэка за месяц (не меньше нуля)."""
    left = _to_decimal(limit) - _to_decimal(used_rub)
    return left if left > 0 else ZERO


def can_reverse(
    amount_rub: Union[Decimal, int, str],
    used_rub: Union[Decimal, int, str],
    limit: Union[Decimal, int, str] = REVERSE_LIMIT,
) -> bool:
    """Укладывается ли сумма вывода в остаток месячного лимита."""
    amount_value = _to_decimal(amount_rub)
    if amount_value <= 0:
        return False
    return amount_value <= reverse_left(used_rub, limit)
