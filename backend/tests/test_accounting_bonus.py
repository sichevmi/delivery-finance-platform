"""Тесты бонусов/кэшбэка (Яндекс Пэй, Тинькофф).

Часть 1 — модели/таблицы: структура, CHECK-и, уникальность (шаг 1).
Часть 2 — чистая логика модуля ``bonus`` без БД (шаг 2).
Часть 3 — API: начисление по операциям, MCC, лимит, пересчёт (шаг 3c).
Часть 4 — API: списание, реверсивный кэшбэк, отчёты, изоляция (шаг 3e).
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from app.modules.accounting import bonus as b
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
from sqlalchemy.exc import IntegrityError

BASE = "/api/v1/accounting"

D = Decimal


# ============================================================
# ЧАСТЬ 1. МОДЕЛИ / ТАБЛИЦЫ
# ============================================================


def _account(db, user_id, type_="card", name="Карта"):
    account = Account(user_id=user_id, name=name, type=type_, currency="RUB")
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def _category(db, user_id, name="Супермаркеты", kind="expense"):
    category = Category(user_id=user_id, name=name, kind=kind)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


def _bonus_account(db, user_id, account_id, **kwargs):
    bonus = BonusAccount(user_id=user_id, account_id=account_id, program="yandex_pay", **kwargs)
    db.add(bonus)
    db.commit()
    db.refresh(bonus)
    return bonus


def test_bonus_tables_exist_and_defaults(db_session, auth_user):
    account = _account(db_session, auth_user.id)
    bonus = _bonus_account(db_session, auth_user.id, account.id)

    assert bonus.id is not None
    assert bonus.points_balance == 0
    assert bonus.monthly_limit == 10000
    assert bonus.point_value == pytest.approx(1.0)
    assert bonus.level is None

    category = _category(db_session, auth_user.id)
    bonus_category = BonusCategory(
        bonus_account_id=bonus.id,
        category_id=category.id,
        rate=5,
        month=12,
        year=2026,
    )
    db_session.add(bonus_category)
    db_session.commit()
    db_session.refresh(bonus_category)
    assert bonus_category.id is not None

    mapping = CategoryMcc(user_id=auth_user.id, category_id=category.id, mcc="5411")
    excluded = BonusExcludedMcc(user_id=auth_user.id, mcc="6011")
    db_session.add_all([mapping, excluded])
    db_session.commit()
    assert mapping.id is not None and excluded.id is not None


def test_transaction_mcc_roundtrip_and_check(db_session, auth_user):
    account = _account(db_session, auth_user.id)
    category = _category(db_session, auth_user.id)
    tx = Transaction(
        user_id=auth_user.id,
        account_id=account.id,
        category_id=category.id,
        kind="expense",
        amount=100,
        occurred_at=datetime(2026, 12, 15, 12, 0),
        source="manual",
        mcc="5411",
    )
    db_session.add(tx)
    db_session.commit()
    db_session.refresh(tx)
    assert tx.mcc == "5411"

    # MCC из 3 цифр — нарушение CHECK
    bad = Transaction(
        user_id=auth_user.id,
        account_id=account.id,
        category_id=category.id,
        kind="expense",
        amount=100,
        occurred_at=datetime(2026, 12, 16, 12, 0),
        source="manual",
        mcc="123",
    )
    db_session.add(bad)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_bonus_transaction_unique_accrual_per_transaction(db_session, auth_user):
    account = _account(db_session, auth_user.id)
    category = _category(db_session, auth_user.id)
    bonus = _bonus_account(db_session, auth_user.id, account.id)
    tx = Transaction(
        user_id=auth_user.id,
        account_id=account.id,
        category_id=category.id,
        kind="expense",
        amount=500,
        occurred_at=datetime(2026, 12, 15, 12, 0),
        source="manual",
    )
    db_session.add(tx)
    db_session.commit()
    db_session.refresh(tx)

    first = BonusTransaction(
        user_id=auth_user.id,
        bonus_account_id=bonus.id,
        transaction_id=tx.id,
        type="accrual",
        points=25,
        rate=5,
        source="manual",
        date=date(2026, 12, 15),
    )
    db_session.add(first)
    db_session.commit()

    # Повторное начисление по той же операции — IntegrityError
    duplicate = BonusTransaction(
        user_id=auth_user.id,
        bonus_account_id=bonus.id,
        transaction_id=tx.id,
        type="accrual",
        points=25,
        rate=5,
        source="manual",
        date=date(2026, 12, 15),
    )
    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_bonus_transaction_type_and_points_checks(db_session, auth_user):
    account = _account(db_session, auth_user.id)
    bonus = _bonus_account(db_session, auth_user.id, account.id)
    bad = BonusTransaction(
        user_id=auth_user.id,
        bonus_account_id=bonus.id,
        type="unknown",
        points=10,
        date=date(2026, 12, 15),
    )
    db_session.add(bad)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    negative = BonusTransaction(
        user_id=auth_user.id,
        bonus_account_id=bonus.id,
        type="accrual",
        points=-1,
        date=date(2026, 12, 15),
    )
    db_session.add(negative)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


# ============================================================
# ЧАСТЬ 2. ЧИСТАЯ ЛОГИКА (bonus.py, без БД)
# ============================================================


def test_normalize_mcc():
    assert b.normalize_mcc("5411") == "5411"
    assert b.normalize_mcc(" 5411 ") == "5411"
    assert b.normalize_mcc("123") is None
    assert b.normalize_mcc("54110") is None
    assert b.normalize_mcc("54a1") is None
    assert b.normalize_mcc(None) is None
    assert b.normalize_mcc("") is None


def test_month_bounds():
    assert b.month_bounds(date(2026, 12, 15)) == (date(2026, 12, 1), date(2026, 12, 31))
    assert b.month_bounds(date(2028, 2, 10)) == (date(2028, 2, 1), date(2028, 2, 29))
    assert b.month_bounds(date(2027, 2, 1)) == (date(2027, 2, 1), date(2027, 2, 28))


def test_compute_points_floor():
    assert b.compute_points(D("199.99"), D("5")) == 9  # 9.9995 → 9
    assert b.compute_points(D("200"), D("5")) == 10
    assert b.compute_points(D("1000"), D("1.5")) == 15
    assert b.compute_points(D("333.33"), D("7")) == 23  # 23.3331 → 23
    assert b.compute_points(D("0.01"), D("1")) == 0
    assert b.compute_points(D("500"), None) == 0
    assert b.compute_points(D("500"), D("0")) == 0
    assert b.compute_points(D("0"), D("5")) == 0
    assert b.compute_points(D("-100"), D("5")) == 0


def test_apply_monthly_limit():
    assert b.apply_monthly_limit(500, 0, 10000) == 500
    assert b.apply_monthly_limit(500, 9900, 10000) == 100  # частичное начисление
    assert b.apply_monthly_limit(500, 10000, 10000) == 0  # лимит исчерпан
    assert b.apply_monthly_limit(500, 12000, 10000) == 0  # лимит превышен
    assert b.apply_monthly_limit(0, 0, 10000) == 0
    assert b.apply_monthly_limit(500, 0, 0) == 0


def test_resolve_category_priority():
    mapping = {"5411": 7, "5812": 8}
    excluded = ["5812", "6011"]

    # MCC из маппинга — приоритет над категорией операции
    assert b.resolve_category("5411", 1, mapping, excluded) == (7, b.REASON_MCC_MAPPED)
    # MCC в исключениях — кэшбэка нет, даже если есть маппинг и категория
    assert b.resolve_category("5812", 1, mapping, excluded) == (None, b.REASON_MCC_EXCLUDED)
    assert b.resolve_category("6011", 1, mapping, excluded) == (None, b.REASON_MCC_EXCLUDED)
    # MCC неизвестен — fallback на категорию операции
    assert b.resolve_category("9999", 5, mapping, excluded) == (
        5,
        b.REASON_FALLBACK_CATEGORY,
    )
    # MCC не задан — fallback на категорию операции
    assert b.resolve_category(None, 5, mapping, excluded) == (5, b.REASON_FALLBACK_CATEGORY)
    # некорректный MCC трактуем как отсутствующий
    assert b.resolve_category("12", 5, mapping, excluded) == (5, b.REASON_FALLBACK_CATEGORY)
    # ни MCC, ни категории
    assert b.resolve_category(None, None, mapping, excluded) == (None, b.REASON_NO_CATEGORY)
    assert b.resolve_category("9999", None, mapping, excluded) == (None, b.REASON_NO_CATEGORY)


def test_find_rate():
    rates = {7: D("5"), 8: D("1.5")}
    assert b.find_rate(rates, 7) == D("5")
    assert b.find_rate(rates, 8) == D("1.5")
    assert b.find_rate(rates, 9) is None
    assert b.find_rate(rates, None) is None
    assert b.find_rate({}, 7) is None


def test_rate_chain_walks_parents_and_guards_cycles():
    # 1 — «Транспорт», 10 — «Такси» (ребёнок), 11 — «Метро» (внук), 12 — корень
    parents = {10: 1, 11: 10, 12: None}
    assert b.rate_chain(11, parents) == [11, 10, 1]
    assert b.rate_chain(12, parents) == [12]
    assert b.rate_chain(None, parents) == []
    assert b.rate_chain(11, None) == [11]
    # цикл в данных не зацикливает обход дерева
    assert b.rate_chain(1, {1: 2, 2: 1}) == [1, 2]


def test_resolve_rate_own_over_parent_over_base():
    parents = {10: 1, 11: 10}  # 10 — ребёнок «Транспорта», 11 — внук
    parent_only = {1: D("2")}  # ставка только у родителя

    # ставка родителя наследуется вниз по цепочке (и не суммируется: 2, а не 2+1.5)
    assert b.resolve_rate(parent_only, 10, parents, D("1.5")) == (
        D("2"),
        1,
        b.RATE_INHERITED,
    )
    assert b.resolve_rate(parent_only, 11, parents, D("1.5")) == (
        D("2"),
        1,
        b.RATE_INHERITED,
    )

    # своя ставка категории приоритетнее родительской и «Все покупки»
    both = {1: D("2"), 10: D("5")}
    assert b.resolve_rate(both, 10, parents, D("1.5")) == (D("5"), 10, b.RATE_OWN)
    # ближайший предок важнее дальнего; суммы ставок нет (5, а не 5+2)
    assert b.resolve_rate(both, 11, parents, D("1.5")) == (D("5"), 10, b.RATE_INHERITED)

    # «Все покупки» — только fallback, когда ни своей, ни у предков ставки нет
    assert b.resolve_rate(both, 20, parents, D("1.5")) == (D("1.5"), None, b.RATE_BASE)
    assert b.resolve_rate(both, 20, parents) == (None, None, b.RATE_NONE)
    # операция без категории: «Все покупки» работает, без неё — 0%
    assert b.resolve_rate(both, None, parents, D("1.5")) == (D("1.5"), None, b.RATE_BASE)
    assert b.resolve_rate({}, None, None, None) == (None, None, b.RATE_NONE)


def test_resolve_rate_inherits_only_downwards():
    parents = {10: 1, 11: 10}
    rates = {10: D("5")}  # ставка только у ребёнка «Такси»

    # ставка потомка не поднимается к родителю: у «Транспорта» только fallback
    assert b.resolve_rate(rates, 1, parents, D("1")) == (D("1"), None, b.RATE_BASE)
    assert b.resolve_rate(rates, 1, parents) == (None, None, b.RATE_NONE)
    # сам потомок и его дети ставку получают
    assert b.resolve_rate(rates, 10, parents) == (D("5"), 10, b.RATE_OWN)
    assert b.resolve_rate(rates, 11, parents) == (D("5"), 10, b.RATE_INHERITED)


def test_resolve_transaction_rate_excluded_mcc_wins():
    common = {
        "mcc_to_category": {"5411": 1},
        "excluded_mcc": ["6011"],
        "rates": {1: D("2")},
        "parents": {10: 1},
        "base_rate": D("1.5"),
    }

    # MCC из маппинга → категория маппинга, её ставка приоритетнее категории операции
    assert b.resolve_transaction_rate("5411", 10, **common) == (D("2"), 1, b.RATE_OWN)
    # неизвестный MCC → категория операции, наследует ставку предка
    assert b.resolve_transaction_rate("9999", 10, **common) == (
        D("2"),
        1,
        b.RATE_INHERITED,
    )
    # исключённый MCC — 0% несмотря на категорию, предков и «Все покупки»
    assert b.resolve_transaction_rate("6011", 1, **common) == (
        None,
        None,
        b.RATE_EXCLUDED,
    )
    assert b.resolve_transaction_rate("6011", None, **common) == (
        None,
        None,
        b.RATE_EXCLUDED,
    )

    # категория без своей ставки и без предков со ставкой → «Все покупки»
    no_tree = {**common, "parents": {}, "rates": {"999": D("7")}}
    assert b.resolve_transaction_rate("5411", 10, **no_tree) == (
        D("1.5"),
        None,
        b.RATE_BASE,
    )


def test_points_to_rub_and_discount_total():
    assert b.points_to_rub(500) == D("500.00")
    assert b.points_to_rub(0) == D("0.00")
    assert b.points_to_rub(123, D("1.5")) == D("184.50")
    # 0.5 копейки округляется вверх
    assert b.points_to_rub(1, D("0.005")) == D("0.01")

    # покупка 400 ₽ + 100 баллов = 500 ₽
    assert b.discount_total(400, 100) == D("500.00")
    assert b.discount_total(D("400.00"), 0) == D("400.00")
    assert b.discount_total(400, 100, D("1.5")) == D("550.00")


def test_can_spend():
    assert b.can_spend(100, 100) is True
    assert b.can_spend(100, 50) is True
    assert b.can_spend(100, 101) is False
    assert b.can_spend(0, 1) is False
    assert b.can_spend(100, 0) is False
    assert b.can_spend(100, -5) is False


def test_reverse_cashback_and_purchase_age():
    assert b.reverse_cashback_points(D("1000"), D("5")) == 50
    assert b.reverse_cashback_points(D("1000"), None) == 0

    today = date(2026, 12, 30)
    assert b.purchase_age_days(date(2026, 12, 30), today) == 0
    assert b.purchase_age_days(date(2026, 12, 1), today) == 29
    assert b.is_reversible(date(2026, 12, 30), today) is True
    assert b.is_reversible(date(2026, 11, 30), today) is True  # ровно 30 дней
    assert b.is_reversible(date(2026, 11, 29), today) is False  # 31 день
    assert b.is_reversible(date(2026, 12, 31), today) is False  # будущее


def test_reverse_limit():
    assert b.reverse_left(D("0")) == D("10000.00")
    assert b.reverse_left(D("9500")) == D("500.00")
    assert b.reverse_left(D("10000")) == D("0.00")
    assert b.reverse_left(D("12000")) == D("0.00")

    assert b.can_reverse(D("400"), D("9500")) is True
    assert b.can_reverse(D("500"), D("9500")) is True
    assert b.can_reverse(D("600"), D("9500")) is False
    assert b.can_reverse(D("0"), D("0")) is False
    assert b.can_reverse(D("100"), D("0"), limit=D("50")) is False


# ============================================================
# ЧАСТЬ 3. НАЧИСЛЕНИЕ КЭШБЭКА ПО ОПЕРАЦИЯМ (API, шаг 3c)
# ============================================================


def _api_account(client, headers, name="Карта"):
    response = client.post(f"{BASE}/accounts", json={"name": name, "type": "card"}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _api_category(client, headers, name, kind="expense", parent_id=None):
    payload = {"name": name, "kind": kind}
    if parent_id is not None:
        payload["parentId"] = parent_id
    response = client.post(f"{BASE}/categories", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _api_transaction(client, headers, account_id, category_id, amount, occurred_at, mcc=None):
    payload = {
        "accountId": account_id,
        "categoryId": category_id,
        "amount": str(amount),
        "occurredAt": occurred_at,
    }
    if mcc is not None:
        payload["mcc"] = mcc
    response = client.post(f"{BASE}/transactions", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _bonus_rate(db_session, bonus_account_id, category_id, rate, month=12, year=2026):
    row = BonusCategory(
        bonus_account_id=bonus_account_id,
        category_id=category_id,
        rate=rate,
        month=month,
        year=year,
    )
    db_session.add(row)
    db_session.commit()
    return row


def _accruals(db_session, transaction_id):
    """Записи начисления по операции (после expire_all — свежие данные из БД)."""
    db_session.expire_all()
    return (
        db_session.query(BonusTransaction)
        .filter(
            BonusTransaction.transaction_id == transaction_id,
            BonusTransaction.type == "accrual",
        )
        .all()
    )


def _points(db_session, bonus_account_id):
    """Текущий баланс баллов бонусного счёта."""
    db_session.expire_all()
    return (
        db_session.query(BonusAccount).filter(BonusAccount.id == bonus_account_id).first()
    ).points_balance


def test_accrual_on_create_and_account_fields(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    category = _api_category(client, auth_headers, "Кафе")
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, category["id"], 5)

    tx = _api_transaction(
        client, auth_headers, account["id"], category["id"], "1000", "2026-12-15T12:00:00"
    )
    assert tx["mcc"] is None
    assert tx["source"] == "manual"

    accruals = _accruals(db_session, tx["id"])
    assert len(accruals) == 1
    record = accruals[0]
    assert record.points == 50
    assert D(str(record.rate)) == D("5")
    assert record.date == date(2026, 12, 15)
    assert record.source == "manual"
    assert record.bonus_account_id == program.id
    assert _points(db_session, program.id) == 50

    accounts = client.get(f"{BASE}/accounts", headers=auth_headers).json()
    card = [a for a in accounts if a["id"] == account["id"]][0]
    assert card["bonusProgram"] == "yandex_pay"
    assert card["bonusPoints"] == 50


def test_no_accrual_without_bonus_program(client, auth_headers, db_session):
    account = _api_account(client, auth_headers)
    category = _api_category(client, auth_headers, "Кафе")

    tx = _api_transaction(
        client, auth_headers, account["id"], category["id"], "1000", "2026-12-15T12:00:00"
    )
    assert _accruals(db_session, tx["id"]) == []

    accounts = client.get(f"{BASE}/accounts", headers=auth_headers).json()
    card = [a for a in accounts if a["id"] == account["id"]][0]
    assert card["bonusProgram"] is None
    assert card["bonusPoints"] is None


def test_accrual_mcc_mapping_excluded_and_fallback(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    cafe = _api_category(client, auth_headers, "Кафе")
    taxi = _api_category(client, auth_headers, "Такси")
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, cafe["id"], 5)
    _bonus_rate(db_session, program.id, taxi["id"], 1)
    db_session.add(CategoryMcc(user_id=auth_user.id, category_id=cafe["id"], mcc="5812"))
    db_session.add(BonusExcludedMcc(user_id=auth_user.id, mcc="6011"))
    db_session.commit()

    # MCC из маппинга ведёт в «Кафе» (5%), хотя категория операции — «Такси» (1%)
    mapped = _api_transaction(
        client,
        auth_headers,
        account["id"],
        taxi["id"],
        "1000",
        "2026-12-16T12:00:00",
        mcc="5812",
    )
    assert mapped["mcc"] == "5812"
    assert [r.points for r in _accruals(db_session, mapped["id"])] == [50]

    # Исключённый MCC — кэшбэка нет вовсе, даже если категория со ставкой
    excluded = _api_transaction(
        client,
        auth_headers,
        account["id"],
        cafe["id"],
        "1000",
        "2026-12-17T12:00:00",
        mcc="6011",
    )
    assert _accruals(db_session, excluded["id"]) == []

    # Неизвестный MCC — fallback на категорию операции («Такси», 1%)
    fallback = _api_transaction(
        client,
        auth_headers,
        account["id"],
        taxi["id"],
        "1000",
        "2026-12-18T12:00:00",
        mcc="9999",
    )
    assert [r.points for r in _accruals(db_session, fallback["id"])] == [10]

    assert _points(db_session, program.id) == 60


def test_accrual_monthly_limit_and_other_month(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    category = _api_category(client, auth_headers, "Кафе")
    program = _bonus_account(db_session, auth_user.id, account["id"], monthly_limit=30)
    _bonus_rate(db_session, program.id, category["id"], 5)  # только декабрь 2026

    # 5% от 1000 = 50 баллов, но лимит месяца 30 — частичное начисление
    first = _api_transaction(
        client, auth_headers, account["id"], category["id"], "1000", "2026-12-10T12:00:00"
    )
    assert [r.points for r in _accruals(db_session, first["id"])] == [30]

    # Лимит исчерпан — начисление не создаётся
    second = _api_transaction(
        client, auth_headers, account["id"], category["id"], "100", "2026-12-11T12:00:00"
    )
    assert _accruals(db_session, second["id"]) == []

    # Ноябрь: ставок на месяц нет — начисления нет
    other_month = _api_transaction(
        client, auth_headers, account["id"], category["id"], "1000", "2026-11-30T12:00:00"
    )
    assert _accruals(db_session, other_month["id"]) == []

    assert _points(db_session, program.id) == 30


def test_update_transaction_recomputes_accrual(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    cafe = _api_category(client, auth_headers, "Кафе")
    pharmacy = _api_category(client, auth_headers, "Аптека")
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, cafe["id"], 5)

    tx = _api_transaction(
        client, auth_headers, account["id"], cafe["id"], "1000", "2026-12-15T10:00:00"
    )
    assert [r.points for r in _accruals(db_session, tx["id"])] == [50]

    # Сумма выросла вдвое — начисление пересчитано
    response = client.patch(
        f"{BASE}/transactions/{tx['id']}", json={"amount": "2000"}, headers=auth_headers
    )
    assert response.status_code == 200, response.text
    assert [r.points for r in _accruals(db_session, tx["id"])] == [100]
    assert _points(db_session, program.id) == 100

    # Категория без ставки — начисление снято, баллы вернулись на баланс
    response = client.patch(
        f"{BASE}/transactions/{tx['id']}",
        json={"categoryId": pharmacy["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert _accruals(db_session, tx["id"]) == []
    assert _points(db_session, program.id) == 0

    # Возврат к категории со ставкой — начисление снова 100 баллов
    response = client.patch(
        f"{BASE}/transactions/{tx['id']}",
        json={"categoryId": cafe["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert [r.points for r in _accruals(db_session, tx["id"])] == [100]

    # Правка только комментария начисление не трогает
    response = client.patch(
        f"{BASE}/transactions/{tx['id']}", json={"comment": "обед"}, headers=auth_headers
    )
    assert response.status_code == 200, response.text
    assert [r.points for r in _accruals(db_session, tx["id"])] == [100]
    assert _points(db_session, program.id) == 100


def test_delete_transaction_removes_accrual(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    category = _api_category(client, auth_headers, "Кафе")
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, category["id"], 5)

    tx = _api_transaction(
        client, auth_headers, account["id"], category["id"], "1000", "2026-12-15T10:00:00"
    )
    assert _points(db_session, program.id) == 50

    response = client.delete(f"{BASE}/transactions/{tx['id']}", headers=auth_headers)
    assert response.status_code == 204, response.text
    db_session.expire_all()
    assert (
        db_session.query(BonusTransaction).filter(BonusTransaction.transaction_id == tx["id"]).all()
        == []
    )
    assert _points(db_session, program.id) == 0


def test_income_transaction_does_not_accrue(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    income = _api_category(client, auth_headers, "Премия", kind="income")
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, income["id"], 5)

    tx = _api_transaction(
        client, auth_headers, account["id"], income["id"], "1000", "2026-12-15T10:00:00"
    )
    assert _accruals(db_session, tx["id"]) == []
    assert _points(db_session, program.id) == 0


def test_transaction_mcc_api_validation_and_clear(client, auth_headers):
    account = _api_account(client, auth_headers)
    category = _api_category(client, auth_headers, "Кафе")

    bad = client.post(
        f"{BASE}/transactions",
        json={
            "accountId": account["id"],
            "categoryId": category["id"],
            "amount": "100",
            "occurredAt": "2026-12-15T10:00:00",
            "mcc": "12",
        },
        headers=auth_headers,
    )
    assert bad.status_code == 422

    tx = _api_transaction(
        client,
        auth_headers,
        account["id"],
        category["id"],
        "100",
        "2026-12-15T10:00:00",
        mcc="5411",
    )
    assert tx["mcc"] == "5411"

    cleared = client.patch(
        f"{BASE}/transactions/{tx['id']}", json={"mcc": ""}, headers=auth_headers
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["mcc"] is None


# ============================================================
# ЧАСТЬ 4. СПИСАНИЕ, РЕВЕРСИВНЫЙ КЭШБЭК, ОТЧЁТЫ, API (шаг 3d)
# ============================================================


def _today():
    return datetime.utcnow().date()


def _today_at(hour=10):
    return f"{_today().isoformat()}T{hour:02d}:00:00"


def _current_month():
    today = _today()
    return {"month": today.month, "year": today.year}


def test_spend_bonus(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    category = _api_category(client, auth_headers, "Кафе")
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, category["id"], 10, **_current_month())

    _api_transaction(client, auth_headers, account["id"], category["id"], "500", _today_at())
    assert _points(db_session, program.id) == 50  # 10% от 500

    response = client.post(
        f"{BASE}/bonus/accounts/{account['id']}/spend",
        json={
            "accountId": account["id"],
            "categoryId": category["id"],
            "money": "400",
            "points": 20,
            "occurredAt": _today_at(12),
        },
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["pointsBalance"] == 30
    assert D(str(data["rub"])) == D("20.00")
    tx_out = data["transaction"]
    assert tx_out["source"] == "bonus_spend"
    assert tx_out["kind"] == "expense"
    assert D(str(tx_out["amount"])) == D("420.00")  # 400 ₽ + 20 баллов
    assert data["bonusTransaction"]["type"] == "redemption"
    assert data["bonusTransaction"]["source"] == "discount"
    assert data["bonusTransaction"]["points"] == 20
    assert data["bonusTransaction"]["transactionId"] == tx_out["id"]

    # На покупку баллами кэшбэк не начисляется
    assert _accruals(db_session, tx_out["id"]) == []
    assert _points(db_session, program.id) == 30

    # Списание больше баланса — 400
    too_much = client.post(
        f"{BASE}/bonus/accounts/{account['id']}/spend",
        json={
            "accountId": account["id"],
            "categoryId": category["id"],
            "money": "0",
            "points": 100,
        },
        headers=auth_headers,
    )
    assert too_much.status_code == 400

    # Операция списания заблокирована от ручной правки/удаления
    patch = client.patch(
        f"{BASE}/transactions/{tx_out['id']}", json={"amount": "1"}, headers=auth_headers
    )
    assert patch.status_code == 400
    delete = client.delete(f"{BASE}/transactions/{tx_out['id']}", headers=auth_headers)
    assert delete.status_code == 400


def test_reverse_cashback_and_guard(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    category = _api_category(client, auth_headers, "Кафе")
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, category["id"], 5, **_current_month())

    purchase = _api_transaction(
        client, auth_headers, account["id"], category["id"], "1000", _today_at()
    )
    assert _points(db_session, program.id) == 50

    response = client.post(
        f"{BASE}/bonus/reverse-cashback",
        json={"transactionId": purchase["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["points"] == 50
    assert D(str(data["rub"])) == D("50.00")
    assert data["pointsBalance"] == 0
    assert data["transaction"]["source"] == "bonus_redemption"
    assert data["transaction"]["kind"] == "income"
    assert D(str(data["transaction"]["amount"])) == D("50.00")
    assert data["bonusTransaction"]["type"] == "redemption"
    assert data["bonusTransaction"]["source"] == "reverse_cashback"
    assert data["bonusTransaction"]["transactionId"] == purchase["id"]
    assert data["bonusTransaction"]["points"] == 50
    assert _points(db_session, program.id) == 0

    # Повторный вывод по той же покупке — 400
    again = client.post(
        f"{BASE}/bonus/reverse-cashback",
        json={"transactionId": purchase["id"]},
        headers=auth_headers,
    )
    assert again.status_code == 400

    # Покупку с выведенным кэшбэком нельзя изменить или удалить
    patch = client.patch(
        f"{BASE}/transactions/{purchase['id']}", json={"amount": "2000"}, headers=auth_headers
    )
    assert patch.status_code == 400
    assert "реверсивный кэшбэк" in patch.json()["detail"]
    assert "изменить" in patch.json()["detail"]
    delete = client.delete(f"{BASE}/transactions/{purchase['id']}", headers=auth_headers)
    assert delete.status_code == 400
    assert "удалить" in delete.json()["detail"]

    # Операция вывода заблокирована от ручной правки/удаления
    income_id = data["transaction"]["id"]
    assert (
        client.patch(
            f"{BASE}/transactions/{income_id}", json={"amount": "1"}, headers=auth_headers
        ).status_code
        == 400
    )
    assert (
        client.delete(f"{BASE}/transactions/{income_id}", headers=auth_headers).status_code == 400
    )


def test_reverse_cashback_reports_and_balance(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    category = _api_category(client, auth_headers, "Кафе")
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, category["id"], 5, **_current_month())

    purchase = _api_transaction(
        client, auth_headers, account["id"], category["id"], "1000", _today_at()
    )
    response = client.post(
        f"{BASE}/bonus/reverse-cashback",
        json={"transactionId": purchase["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text

    # Реверсивный кэшбэк — не доход в сводке: расход 1000, доход 0
    summary = client.get(f"{BASE}/reports/summary", headers=auth_headers).json()
    assert D(str(summary["income"])) == D("0.00")
    assert D(str(summary["expense"])) == D("1000.00")

    # Но деньги реально зачислены на счёт: баланс -1000 + 50 = -950
    accounts = client.get(f"{BASE}/accounts", headers=auth_headers).json()
    card = [a for a in accounts if a["id"] == account["id"]][0]
    assert D(str(card["balance"])) == D("-950.00")
    assert card["bonusPoints"] == 0

    # Операция остаётся в списке (source='bonus_redemption'), но не в суммах
    listed = client.get(
        f"{BASE}/transactions",
        params={"source": "bonus_redemption"},
        headers=auth_headers,
    ).json()
    assert listed["total"] == 1
    assert listed["items"][0]["source"] == "bonus_redemption"
    assert D(str(listed["sumIncome"])) == D("0.00")


def test_reverse_cashback_age_and_no_accrual(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    cafe = _api_category(client, auth_headers, "Кафе")
    pharmacy = _api_category(client, auth_headers, "Аптека")
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, cafe["id"], 5, **_current_month())

    # Покупка старше 30 дней — вывод недоступен
    old_day = _today() - timedelta(days=40)
    old = _api_transaction(
        client,
        auth_headers,
        account["id"],
        cafe["id"],
        "1000",
        f"{old_day.isoformat()}T10:00:00",
    )
    old_reverse = client.post(
        f"{BASE}/bonus/reverse-cashback",
        json={"transactionId": old["id"]},
        headers=auth_headers,
    )
    assert old_reverse.status_code == 400
    assert "30 дней" in old_reverse.json()["detail"]

    # Покупка без начисления (категория без ставки) — 400
    fresh = _api_transaction(
        client, auth_headers, account["id"], pharmacy["id"], "1000", _today_at()
    )
    fresh_reverse = client.post(
        f"{BASE}/bonus/reverse-cashback",
        json={"transactionId": fresh["id"]},
        headers=auth_headers,
    )
    assert fresh_reverse.status_code == 400
    assert "не начислялись баллы" in fresh_reverse.json()["detail"]

    # Доход — не покупка: реверсивный кэшбэк недоступен
    income = _api_category(client, auth_headers, "Премия", kind="income")
    income_tx = _api_transaction(
        client, auth_headers, account["id"], income["id"], "1000", _today_at()
    )
    income_reverse = client.post(
        f"{BASE}/bonus/reverse-cashback",
        json={"transactionId": income_tx["id"]},
        headers=auth_headers,
    )
    assert income_reverse.status_code == 400
    assert "только для расхода" in income_reverse.json()["detail"]


def test_reverse_cashback_monthly_limit(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    category = _api_category(client, auth_headers, "Кафе")
    program = _bonus_account(db_session, auth_user.id, account["id"], monthly_limit=1000000)
    _bonus_rate(db_session, program.id, category["id"], 100, **_current_month())

    # 100% от 10 000 ₽ = 10 000 баллов = 10 000 ₽ — ровно лимит вывода за месяц
    first = _api_transaction(
        client, auth_headers, account["id"], category["id"], "10000", _today_at(9)
    )
    first_reverse = client.post(
        f"{BASE}/bonus/reverse-cashback",
        json={"transactionId": first["id"]},
        headers=auth_headers,
    )
    assert first_reverse.status_code == 201, first_reverse.text
    assert D(str(first_reverse.json()["rub"])) == D("10000.00")
    assert first_reverse.json()["pointsBalance"] == 0

    # Следующий вывод в том же месяце уже не влезает в лимит
    second = _api_transaction(
        client, auth_headers, account["id"], category["id"], "100", _today_at(10)
    )
    assert _points(db_session, program.id) == 100
    second_reverse = client.post(
        f"{BASE}/bonus/reverse-cashback",
        json={"transactionId": second["id"]},
        headers=auth_headers,
    )
    assert second_reverse.status_code == 400
    assert "лимит" in second_reverse.json()["detail"]
    assert _points(db_session, program.id) == 100

    # В деталях видно, что месячный лимит вывода исчерпан
    detail = client.get(f"{BASE}/bonus/accounts/{account['id']}", headers=auth_headers).json()
    assert D(str(detail["redeemedRubThisMonth"])) == D("10000.00")
    assert D(str(detail["reverseLimitLeft"])) == D("0.00")


def test_bonus_account_crud_and_categories(client, auth_headers):
    account = _api_account(client, auth_headers)
    cafe = _api_category(client, auth_headers, "Кафе")
    taxi = _api_category(client, auth_headers, "Такси")

    created = client.post(
        f"{BASE}/bonus/accounts",
        json={"accountId": account["id"], "program": "tinkoff", "monthlyLimit": 5000},
        headers=auth_headers,
    )
    assert created.status_code == 201, created.text
    data = created.json()
    assert data["program"] == "tinkoff"
    assert data["monthlyLimit"] == 5000
    assert data["pointsBalance"] == 0
    assert data["limitLeft"] == 5000
    assert D(str(data["reverseLimitLeft"])) == D("10000.00")

    # Повторная привязка к тому же счёту — 400
    duplicate = client.post(
        f"{BASE}/bonus/accounts", json={"accountId": account["id"]}, headers=auth_headers
    )
    assert duplicate.status_code == 400

    # Не карта — 400
    cash = client.post(
        f"{BASE}/accounts", json={"name": "Наличные", "type": "cash"}, headers=auth_headers
    ).json()
    not_card = client.post(
        f"{BASE}/bonus/accounts", json={"accountId": cash["id"]}, headers=auth_headers
    )
    assert not_card.status_code == 400

    # Категории на месяц
    put = client.put(
        f"{BASE}/bonus/accounts/{account['id']}/categories",
        json={
            "month": 12,
            "year": 2026,
            "categories": [
                {"categoryId": cafe["id"], "rate": "5"},
                {"categoryId": taxi["id"], "rate": "1"},
            ],
        },
        headers=auth_headers,
    )
    assert put.status_code == 200, put.text
    rows = put.json()
    assert len(rows) == 2
    assert {row["categoryName"] for row in rows} == {"Кафе", "Такси"}
    assert D(str(rows[0]["rate"])) == D("5")

    # Замена набора вытесняет прежние категории месяца
    replaced = client.put(
        f"{BASE}/bonus/accounts/{account['id']}/categories",
        json={
            "month": 12,
            "year": 2026,
            "categories": [{"categoryId": taxi["id"], "rate": "2"}],
        },
        headers=auth_headers,
    )
    assert replaced.status_code == 200, replaced.text
    assert [(row["categoryName"], D(str(row["rate"]))) for row in replaced.json()] == [
        ("Такси", D("2"))
    ]

    listed = client.get(
        f"{BASE}/bonus/accounts/{account['id']}/categories",
        params={"month": 12, "year": 2026},
        headers=auth_headers,
    )
    assert listed.status_code == 200
    assert [row["categoryId"] for row in listed.json()] == [taxi["id"]]

    # Доходную категорию в кэшбэк добавить нельзя
    income = _api_category(client, auth_headers, "Премия", kind="income")
    bad_category = client.put(
        f"{BASE}/bonus/accounts/{account['id']}/categories",
        json={
            "month": 12,
            "year": 2026,
            "categories": [{"categoryId": income["id"], "rate": "5"}],
        },
        headers=auth_headers,
    )
    assert bad_category.status_code == 400

    # PATCH программы
    patched = client.patch(
        f"{BASE}/bonus/accounts/{account['id']}",
        json={"monthlyLimit": 7000, "level": "gold"},
        headers=auth_headers,
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["monthlyLimit"] == 7000
    assert patched.json()["level"] == "gold"

    # Детали программы
    detail = client.get(f"{BASE}/bonus/accounts/{account['id']}", headers=auth_headers)
    assert detail.status_code == 200
    body = detail.json()
    today = _today()
    assert body["program"] == "tinkoff"
    assert body["pointsBalance"] == 0
    assert body["monthlyLimit"] == 7000
    assert body["limitLeft"] == 7000
    assert body["month"] == today.month
    assert body["year"] == today.year
    assert D(str(body["reverseLimitLeft"])) == D("10000.00")
    assert body["history"] == []

    # Отвязка программы
    deleted = client.delete(f"{BASE}/bonus/accounts/{account['id']}", headers=auth_headers)
    assert deleted.status_code == 204
    missing = client.get(f"{BASE}/bonus/accounts/{account['id']}", headers=auth_headers)
    assert missing.status_code == 404


def test_category_mcc_and_excluded_mcc_api(client, auth_headers):
    cafe = _api_category(client, auth_headers, "Кафе")
    taxi = _api_category(client, auth_headers, "Такси")

    added = client.post(
        f"{BASE}/bonus/category-mcc",
        json={"categoryId": cafe["id"], "mcc": "5812"},
        headers=auth_headers,
    )
    assert added.status_code == 201, added.text
    assert added.json()["mcc"] == "5812"

    # Тот же MCC — смена категории (upsert, без дубля)
    moved = client.post(
        f"{BASE}/bonus/category-mcc",
        json={"categoryId": taxi["id"], "mcc": "5812"},
        headers=auth_headers,
    )
    assert moved.status_code == 201, moved.text
    rows = client.get(f"{BASE}/bonus/category-mcc", headers=auth_headers).json()
    assert [(row["mcc"], row["categoryId"]) for row in rows] == [("5812", taxi["id"])]

    # Некорректный MCC — 422 (валидатор схемы)
    bad_mcc = client.post(
        f"{BASE}/bonus/category-mcc",
        json={"categoryId": taxi["id"], "mcc": "12"},
        headers=auth_headers,
    )
    assert bad_mcc.status_code == 422

    # Доходная категория в маппинге — 400
    income = _api_category(client, auth_headers, "Премия", kind="income")
    bad_category = client.post(
        f"{BASE}/bonus/category-mcc",
        json={"categoryId": income["id"], "mcc": "5813"},
        headers=auth_headers,
    )
    assert bad_category.status_code == 400

    removed = client.delete(f"{BASE}/bonus/category-mcc/5812", headers=auth_headers)
    assert removed.status_code == 204
    assert client.get(f"{BASE}/bonus/category-mcc", headers=auth_headers).json() == []
    assert client.delete(f"{BASE}/bonus/category-mcc/5812", headers=auth_headers).status_code == 404

    # Исключённые MCC
    excluded = client.post(f"{BASE}/bonus/excluded-mcc", json={"mcc": "6011"}, headers=auth_headers)
    assert excluded.status_code == 201, excluded.text
    duplicate = client.post(
        f"{BASE}/bonus/excluded-mcc", json={"mcc": "6011"}, headers=auth_headers
    )
    assert duplicate.status_code == 400
    listed = client.get(f"{BASE}/bonus/excluded-mcc", headers=auth_headers).json()
    assert [row["mcc"] for row in listed] == ["6011"]
    assert client.delete(f"{BASE}/bonus/excluded-mcc/6011", headers=auth_headers).status_code == 204
    assert client.get(f"{BASE}/bonus/excluded-mcc", headers=auth_headers).json() == []
    assert client.delete(f"{BASE}/bonus/excluded-mcc/6011", headers=auth_headers).status_code == 404


def test_bonus_endpoints_isolation(client, auth_headers, second_user_headers, second_user):
    account = _api_account(client, auth_headers)
    created = client.post(
        f"{BASE}/bonus/accounts", json={"accountId": account["id"]}, headers=auth_headers
    )
    assert created.status_code == 201, created.text

    # Чужой пользователь не видит и не меняет программу
    assert (
        client.get(
            f"{BASE}/bonus/accounts/{account['id']}", headers=second_user_headers
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"{BASE}/bonus/accounts/{account['id']}",
            json={"monthlyLimit": 1},
            headers=second_user_headers,
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"{BASE}/bonus/accounts/{account['id']}", headers=second_user_headers
        ).status_code
        == 404
    )
    # Привязать программу к чужому счёту нельзя
    foreign = client.post(
        f"{BASE}/bonus/accounts", json={"accountId": account["id"]}, headers=second_user_headers
    )
    assert foreign.status_code == 404


# ============================================================
# ЧАСТЬ 5. АУДИТ, ИСТОРИЯ, ИЗОЛЯЦИЯ (шаг 3e)
# ============================================================


def test_program_delete_blocked_with_bonus_operations(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    category = _api_category(client, auth_headers, "Кафе")
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, category["id"], 5, **_current_month())

    purchase = _api_transaction(
        client, auth_headers, account["id"], category["id"], "1000", _today_at()
    )
    reversed_ = client.post(
        f"{BASE}/bonus/reverse-cashback",
        json={"transactionId": purchase["id"]},
        headers=auth_headers,
    )
    assert reversed_.status_code == 201, reversed_.text

    # Списанные/выведенные баллы — часть уже случившегося: программа не удаляется,
    # операции остаются в аудите и заблокированы от ручной правки
    blocked = client.delete(f"{BASE}/bonus/accounts/{account['id']}", headers=auth_headers)
    assert blocked.status_code == 400
    assert "Нельзя удалить программу" in blocked.json()["detail"]

    detail = client.get(f"{BASE}/bonus/accounts/{account['id']}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["pointsBalance"] == 0
    assert D(str(detail.json()["redeemedRubThisMonth"])) == D("50.00")

    # Покупка с выведенным кэшбэком по-прежнему защищена от правки/удаления
    assert (
        client.patch(
            f"{BASE}/transactions/{purchase['id']}",
            json={"amount": "2000"},
            headers=auth_headers,
        ).status_code
        == 400
    )
    assert (
        client.delete(f"{BASE}/transactions/{purchase['id']}", headers=auth_headers).status_code
        == 400
    )
    income_id = reversed_.json()["transaction"]["id"]
    assert (
        client.delete(f"{BASE}/transactions/{income_id}", headers=auth_headers).status_code == 400
    )


def test_bonus_spend_requires_program(client, auth_headers):
    account = _api_account(client, auth_headers)
    category = _api_category(client, auth_headers, "Кафе")
    response = client.post(
        f"{BASE}/bonus/accounts/{account['id']}/spend",
        json={
            "accountId": account["id"],
            "categoryId": category["id"],
            "money": "100",
            "points": 10,
        },
        headers=auth_headers,
    )
    assert response.status_code == 404
    assert "Бонусная программа не найдена" in response.json()["detail"]


def test_bonus_detail_history(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    category = _api_category(client, auth_headers, "Кафе")
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, category["id"], 10, **_current_month())

    purchase = _api_transaction(
        client, auth_headers, account["id"], category["id"], "500", _today_at()
    )
    spend = client.post(
        f"{BASE}/bonus/accounts/{account['id']}/spend",
        json={
            "accountId": account["id"],
            "categoryId": category["id"],
            "money": "0",
            "points": 10,
            "occurredAt": _today_at(12),
        },
        headers=auth_headers,
    )
    assert spend.status_code == 201, spend.text
    spend_tx_id = spend.json()["transaction"]["id"]

    detail = client.get(f"{BASE}/bonus/accounts/{account['id']}", headers=auth_headers).json()
    assert detail["pointsBalance"] == 40  # 50 начислено − 10 списано
    assert detail["accruedThisMonth"] == 50
    assert detail["limitLeft"] == 10000 - 50
    assert D(str(detail["redeemedRubThisMonth"])) == D("0.00")

    history = detail["history"]
    assert len(history) == 2
    # Свежее — сверху: сначала списание (скидка), затем начисление
    assert history[0]["type"] == "redemption"
    assert history[0]["source"] == "discount"
    assert history[0]["points"] == 10
    assert history[0]["transactionId"] == spend_tx_id
    assert history[1]["type"] == "accrual"
    assert history[1]["source"] == "manual"
    assert history[1]["points"] == 50
    assert history[1]["transactionId"] == purchase["id"]
    assert D(str(history[1]["rate"])) == D("10")


def test_mcc_mapping_isolation(client, auth_headers, second_user_headers):
    cafe = _api_category(client, auth_headers, "Кафе")
    first = client.post(
        f"{BASE}/bonus/category-mcc",
        json={"categoryId": cafe["id"], "mcc": "5812"},
        headers=auth_headers,
    )
    assert first.status_code == 201, first.text

    # У второго пользователя свои пустые списки
    assert client.get(f"{BASE}/bonus/category-mcc", headers=second_user_headers).json() == []
    assert client.get(f"{BASE}/bonus/excluded-mcc", headers=second_user_headers).json() == []

    # Привязать MCC к чужой категории нельзя
    foreign = client.post(
        f"{BASE}/bonus/category-mcc",
        json={"categoryId": cafe["id"], "mcc": "5813"},
        headers=second_user_headers,
    )
    assert foreign.status_code == 404

    # Тот же MCC у второго пользователя — отдельная запись, чужой маппинг не задет
    own_category = _api_category(client, second_user_headers, "Своё кафе")
    own = client.post(
        f"{BASE}/bonus/category-mcc",
        json={"categoryId": own_category["id"], "mcc": "5812"},
        headers=second_user_headers,
    )
    assert own.status_code == 201, own.text
    assert (
        client.delete(f"{BASE}/bonus/category-mcc/5812", headers=second_user_headers).status_code
        == 204
    )
    rows = client.get(f"{BASE}/bonus/category-mcc", headers=auth_headers).json()
    assert [(row["mcc"], row["categoryId"]) for row in rows] == [("5812", cafe["id"])]

    # Исключённые MCC тоже раздельные
    added = client.post(f"{BASE}/bonus/excluded-mcc", json={"mcc": "6011"}, headers=auth_headers)
    assert added.status_code == 201, added.text
    assert client.get(f"{BASE}/bonus/excluded-mcc", headers=second_user_headers).json() == []
    assert (
        client.delete(f"{BASE}/bonus/excluded-mcc/6011", headers=second_user_headers).status_code
        == 404
    )


# ============================================================
# ЧАСТЬ 5. НАСЛЕДОВАНИЕ СТАВОК И «ВСЕ ПОКУПКИ» (fallback)
# ============================================================


def test_accrual_inherits_parent_rate_down_the_tree(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    transport = _api_category(client, auth_headers, "Транспорт")
    taxi = _api_category(client, auth_headers, "Такси", parent_id=transport["id"])
    metro = _api_category(client, auth_headers, "Метро", parent_id=taxi["id"])
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, transport["id"], 2)  # только родитель, 2%

    # Ребёнок без своей ставки наследует ставку родителя: 2% от 1000 = 20 баллов
    taxi_tx = _api_transaction(
        client, auth_headers, account["id"], taxi["id"], "1000", "2026-12-10T12:00:00"
    )
    taxi_accruals = _accruals(db_session, taxi_tx["id"])
    assert [r.points for r in taxi_accruals] == [20]
    assert D(str(taxi_accruals[0].rate)) == D("2")

    # Внук наследует ставку по цепочке предков
    metro_tx = _api_transaction(
        client, auth_headers, account["id"], metro["id"], "1000", "2026-12-11T12:00:00"
    )
    assert [r.points for r in _accruals(db_session, metro_tx["id"])] == [20]

    # Своя ставка ребёнка приоритетнее родительской и не суммируется (5%, не 5+2)
    _bonus_rate(db_session, program.id, taxi["id"], 5)
    own_tx = _api_transaction(
        client, auth_headers, account["id"], taxi["id"], "1000", "2026-12-12T12:00:00"
    )
    assert [r.points for r in _accruals(db_session, own_tx["id"])] == [50]

    # Внук без своей ставки берёт ставку ближайшего предка («Такси», 5%)
    metro_own_tx = _api_transaction(
        client, auth_headers, account["id"], metro["id"], "1000", "2026-12-13T12:00:00"
    )
    assert [r.points for r in _accruals(db_session, metro_own_tx["id"])] == [50]

    assert _points(db_session, program.id) == 20 + 20 + 50 + 50


def test_accrual_child_rate_does_not_leak_upwards(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    transport = _api_category(client, auth_headers, "Транспорт")
    taxi = _api_category(client, auth_headers, "Такси", parent_id=transport["id"])
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, taxi["id"], 5)  # ставка только у потомка

    # Ставка потомка не поднимается к родителю — у «Транспорта» начисления нет
    parent_tx = _api_transaction(
        client, auth_headers, account["id"], transport["id"], "1000", "2026-12-10T12:00:00"
    )
    assert _accruals(db_session, parent_tx["id"]) == []

    # Сам потомок ставку получает
    child_tx = _api_transaction(
        client, auth_headers, account["id"], taxi["id"], "1000", "2026-12-11T12:00:00"
    )
    assert [r.points for r in _accruals(db_session, child_tx["id"])] == [50]
    assert _points(db_session, program.id) == 50


def test_accrual_base_rate_all_purchases_fallback(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    clothes = _api_category(client, auth_headers, "Одежда")
    transport = _api_category(client, auth_headers, "Транспорт")
    taxi = _api_category(client, auth_headers, "Такси", parent_id=transport["id"])
    other = _api_category(client, auth_headers, "Прочее")
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, None, 2)  # «Все покупки» 2%, категорий нет

    # Любая покупка без своей ставки получает «Все покупки»: 2% от 1000 = 20
    fallback = _api_transaction(
        client, auth_headers, account["id"], other["id"], "1000", "2026-12-10T12:00:00"
    )
    assert [r.points for r in _accruals(db_session, fallback["id"])] == [20]

    # Своя ставка категории приоритетнее «Все покупки» и не суммируется (5%, не 5+2)
    _bonus_rate(db_session, program.id, clothes["id"], 5)
    own = _api_transaction(
        client, auth_headers, account["id"], clothes["id"], "1000", "2026-12-11T12:00:00"
    )
    assert [r.points for r in _accruals(db_session, own["id"])] == [50]

    # Ставка родителя тоже приоритетнее «Все покупки»: 3% от 1000 = 30
    _bonus_rate(db_session, program.id, transport["id"], 3)
    inherited = _api_transaction(
        client, auth_headers, account["id"], taxi["id"], "1000", "2026-12-12T12:00:00"
    )
    assert [r.points for r in _accruals(db_session, inherited["id"])] == [30]

    assert _points(db_session, program.id) == 20 + 50 + 30


def test_accrual_excluded_mcc_beats_base_rate_and_tree(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    transport = _api_category(client, auth_headers, "Транспорт")
    taxi = _api_category(client, auth_headers, "Такси", parent_id=transport["id"])
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, transport["id"], 2)  # ставка родителя
    _bonus_rate(db_session, program.id, None, 1)  # «Все покупки»
    db_session.add(BonusExcludedMcc(user_id=auth_user.id, mcc="6011"))
    db_session.commit()

    # Исключённый MCC — 0% несмотря на ставку родителя и «Все покупки»
    excluded = _api_transaction(
        client,
        auth_headers,
        account["id"],
        taxi["id"],
        "1000",
        "2026-12-10T12:00:00",
        mcc="6011",
    )
    assert _accruals(db_session, excluded["id"]) == []
    assert _points(db_session, program.id) == 0

    # Без исключённого MCC та же покупка получает ставку родителя (2% = 20)
    normal = _api_transaction(
        client,
        auth_headers,
        account["id"],
        taxi["id"],
        "1000",
        "2026-12-11T12:00:00",
        mcc="5411",
    )
    assert [r.points for r in _accruals(db_session, normal["id"])] == [20]
    assert _points(db_session, program.id) == 20


def test_accrual_inherited_rate_via_mcc_mapping(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    transport = _api_category(client, auth_headers, "Транспорт")
    taxi = _api_category(client, auth_headers, "Такси", parent_id=transport["id"])
    groceries = _api_category(client, auth_headers, "Супермаркеты")
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, transport["id"], 2)  # ставка только у родителя
    db_session.add(CategoryMcc(user_id=auth_user.id, category_id=taxi["id"], mcc="4121"))
    db_session.commit()

    # MCC «4121» ведёт в «Такси», которая наследует 2% «Транспорта»
    tx = _api_transaction(
        client,
        auth_headers,
        account["id"],
        groceries["id"],
        "1000",
        "2026-12-10T12:00:00",
        mcc="4121",
    )
    assert [r.points for r in _accruals(db_session, tx["id"])] == [20]
    assert _points(db_session, program.id) == 20


def test_accrual_monthly_limit_with_base_rate(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    other = _api_category(client, auth_headers, "Прочее")
    program = _bonus_account(db_session, auth_user.id, account["id"])  # лимит 10 000
    _bonus_rate(db_session, program.id, None, 2)  # «Все покупки» 2%

    # 2% от 1 000 000 = 20 000 баллов, но лимит месяца 10 000 — частичное начисление
    first = _api_transaction(
        client, auth_headers, account["id"], other["id"], "1000000", "2026-12-10T12:00:00"
    )
    first_accruals = _accruals(db_session, first["id"])
    assert [r.points for r in first_accruals] == [10000]
    assert D(str(first_accruals[0].rate)) == D("2")

    # Лимит исчерпан — следующая покупка начисления не даёт
    second = _api_transaction(
        client, auth_headers, account["id"], other["id"], "1000", "2026-12-11T12:00:00"
    )
    assert _accruals(db_session, second["id"]) == []
    assert _points(db_session, program.id) == 10000

    # В другом месяце базовая ставка не действует — начисления нет
    other_month = _api_transaction(
        client, auth_headers, account["id"], other["id"], "1000", "2026-11-30T12:00:00"
    )
    assert _accruals(db_session, other_month["id"]) == []


def test_bonus_base_rate_crud_and_unique_row(client, auth_headers, db_session):
    account = _api_account(client, auth_headers)
    cafe = _api_category(client, auth_headers, "Кафе")
    month = _current_month()
    created = client.post(
        f"{BASE}/bonus/accounts", json={"accountId": account["id"]}, headers=auth_headers
    )
    assert created.status_code == 201, created.text
    bonus_account_id = created.json()["id"]

    put = client.put(
        f"{BASE}/bonus/accounts/{account['id']}/categories",
        json={
            **month,
            "categories": [{"categoryId": cafe["id"], "rate": "5"}],
            "baseRate": "2",
        },
        headers=auth_headers,
    )
    assert put.status_code == 200, put.text
    # «Все покупки» в список категорий не попадает — она отдельным полем baseRate
    assert [row["categoryId"] for row in put.json()] == [cafe["id"]]

    detail = client.get(f"{BASE}/bonus/accounts/{account['id']}", headers=auth_headers)
    assert detail.status_code == 200
    assert D(str(detail.json()["baseRate"])) == D("2")

    # В БД «Все покупки» — строка с category_id IS NULL
    db_session.expire_all()
    base_rows = (
        db_session.query(BonusCategory)
        .filter(
            BonusCategory.bonus_account_id == bonus_account_id,
            BonusCategory.category_id.is_(None),
        )
        .all()
    )
    assert [D(str(row.rate)) for row in base_rows] == [D("2")]

    # Вторая базовая ставка на тот же месяц запрещена частичным уникальным индексом
    db_session.add(
        BonusCategory(
            bonus_account_id=bonus_account_id,
            category_id=None,
            rate=3,
            month=month["month"],
            year=month["year"],
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # PUT без baseRate снимает «Все покупки»
    cleared = client.put(
        f"{BASE}/bonus/accounts/{account['id']}/categories",
        json={**month, "categories": [{"categoryId": cafe["id"], "rate": "5"}]},
        headers=auth_headers,
    )
    assert cleared.status_code == 200, cleared.text
    detail = client.get(f"{BASE}/bonus/accounts/{account['id']}", headers=auth_headers).json()
    assert detail["baseRate"] is None

    # baseRate = 0 отклоняется валидацией
    bad = client.put(
        f"{BASE}/bonus/accounts/{account['id']}/categories",
        json={**month, "categories": [], "baseRate": "0"},
        headers=auth_headers,
    )
    assert bad.status_code == 422


# ============================================================
# ЧАСТЬ 7. КОРРЕКТИРОВКА БАЛАНСА (adjustment)
# ============================================================


def _adjust(client, headers, account_id, points, comment=None, day=None):
    """POST корректировки баланса баллов."""
    payload = {"points": points}
    if comment is not None:
        payload["comment"] = comment
    if day is not None:
        payload["date"] = day
    return client.post(f"{BASE}/bonus/accounts/{account_id}/adjust", json=payload, headers=headers)


def _adjustments(db_session, bonus_account_id):
    """Записи корректировки баланса (после expire_all — свежие данные из БД)."""
    db_session.expire_all()
    return (
        db_session.query(BonusTransaction)
        .filter(
            BonusTransaction.bonus_account_id == bonus_account_id,
            BonusTransaction.type == "adjustment",
        )
        .all()
    )


def test_bonus_adjust_positive_and_negative(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    program = _bonus_account(db_session, auth_user.id, account["id"])
    today = _today()
    old_day = (today - timedelta(days=60)).isoformat()

    # +N: начальный баланс (баллы уже есть в банке)
    created = _adjust(
        client, auth_headers, account["id"], 5000, "Начальный баланс", today.isoformat()
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["pointsBalance"] == 5000
    record = body["bonusTransaction"]
    assert record["type"] == "adjustment"
    assert record["points"] == 5000
    assert record["source"] == "manual"
    assert record["comment"] == "Начальный баланс"
    assert record["rate"] is None
    assert record["transactionId"] is None
    assert record["date"] == today.isoformat()
    assert _points(db_session, program.id) == 5000

    # −N: списание части баллов
    down = _adjust(client, auth_headers, account["id"], -1200, "Списание")
    assert down.status_code == 201, down.text
    assert down.json()["pointsBalance"] == 3800
    assert _points(db_session, program.id) == 3800

    # −N больше баланса — 400, баланс и история не меняются
    too_much = _adjust(client, auth_headers, account["id"], -999999)
    assert too_much.status_code == 400
    assert "Недостаточно баллов" in too_much.json()["detail"]
    assert _points(db_session, program.id) == 3800
    assert len(_adjustments(db_session, program.id)) == 2

    # 0 баллов — отклоняется валидацией
    assert _adjust(client, auth_headers, account["id"], 0).status_code == 422

    # Дата корректировки задаётся вручную; комментарий обрезается по краям
    dated = _adjust(client, auth_headers, account["id"], 100, "  Правка  ", old_day)
    assert dated.status_code == 201, dated.text
    assert dated.json()["pointsBalance"] == 3900
    assert dated.json()["bonusTransaction"]["comment"] == "Правка"
    assert dated.json()["bonusTransaction"]["date"] == old_day

    # Деталь программы: баланс совпадает, корректировки видны в истории,
    # начислением месяца они не считаются
    detail = client.get(f"{BASE}/bonus/accounts/{account['id']}", headers=auth_headers).json()
    assert detail["pointsBalance"] == 3900
    assert detail["accruedThisMonth"] == 0
    assert detail["limitLeft"] == detail["monthlyLimit"]

    history = detail["history"]
    assert len(history) == 3
    by_comment = {row["comment"]: row for row in history}
    assert by_comment["Начальный баланс"]["type"] == "adjustment"
    assert by_comment["Начальный баланс"]["points"] == 5000
    assert by_comment["Начальный баланс"]["source"] == "manual"
    assert by_comment["Списание"]["points"] == -1200
    assert by_comment["Правка"]["points"] == 100
    assert by_comment["Правка"]["date"] == old_day
    # Свежее — сверху: давняя корректировка идёт последней
    assert history[-1]["comment"] == "Правка"


def test_bonus_adjust_ignores_monthly_limit(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    cafe = _api_category(client, auth_headers, "Кафе")
    program = _bonus_account(db_session, auth_user.id, account["id"], monthly_limit=30)
    _bonus_rate(db_session, program.id, cafe["id"], 5, **_current_month())

    adjusted = _adjust(client, auth_headers, account["id"], 5000, "Начальный баланс")
    assert adjusted.status_code == 201, adjusted.text
    assert adjusted.json()["pointsBalance"] == 5000

    # Корректировка не съедает лимит начисления месяца
    detail = client.get(f"{BASE}/bonus/accounts/{account['id']}", headers=auth_headers).json()
    assert detail["accruedThisMonth"] == 0
    assert detail["limitLeft"] == 30

    # Кэшбэк за покупку по-прежнему ограничен лимитом 30 баллов
    purchase = _api_transaction(
        client, auth_headers, account["id"], cafe["id"], "1000", _today_at()
    )
    accruals = _accruals(db_session, purchase["id"])
    assert len(accruals) == 1
    assert accruals[0].points == 30  # 5% от 1000 = 50, но лимит 30
    assert _points(db_session, program.id) == 5030

    detail = client.get(f"{BASE}/bonus/accounts/{account['id']}", headers=auth_headers).json()
    assert detail["accruedThisMonth"] == 30
    assert detail["limitLeft"] == 0
    assert detail["pointsBalance"] == 5030


def test_bonus_adjust_survives_accrual_recalc_and_delete(
    client, auth_headers, auth_user, db_session
):
    account = _api_account(client, auth_headers)
    cafe = _api_category(client, auth_headers, "Кафе")
    program = _bonus_account(db_session, auth_user.id, account["id"])
    _bonus_rate(db_session, program.id, cafe["id"], 10, **_current_month())

    purchase = _api_transaction(client, auth_headers, account["id"], cafe["id"], "500", _today_at())
    assert _points(db_session, program.id) == 50  # начисление 10% от 500

    adjusted = _adjust(client, auth_headers, account["id"], 100, "Начальный баланс")
    assert adjusted.status_code == 201, adjusted.text
    assert adjusted.json()["pointsBalance"] == 150

    # Пересчёт начисления при изменении покупки корректировку не трогает
    changed = client.patch(
        f"{BASE}/transactions/{purchase['id']}",
        json={"amount": "1000"},
        headers=auth_headers,
    )
    assert changed.status_code == 200, changed.text
    assert _points(db_session, program.id) == 200  # 100 (adjust) + 100 (10% от 1000)

    # Удаление покупки снимает только начисление, корректировка остаётся
    deleted = client.delete(f"{BASE}/transactions/{purchase['id']}", headers=auth_headers)
    assert deleted.status_code == 204, deleted.text
    assert _points(db_session, program.id) == 100
    assert len(_adjustments(db_session, program.id)) == 1

    detail = client.get(f"{BASE}/bonus/accounts/{account['id']}", headers=auth_headers).json()
    assert detail["pointsBalance"] == 100
    assert [row["type"] for row in detail["history"]] == ["adjustment"]
    assert detail["history"][0]["comment"] == "Начальный баланс"


def test_bonus_adjust_enables_spend(client, auth_headers, auth_user, db_session):
    account = _api_account(client, auth_headers)
    cafe = _api_category(client, auth_headers, "Кафе")
    program = _bonus_account(db_session, auth_user.id, account["id"])

    adjusted = _adjust(client, auth_headers, account["id"], 100, "Начальный баланс")
    assert adjusted.status_code == 201, adjusted.text

    # Скорректированные баллы сразу доступны для оплаты покупки
    spend = client.post(
        f"{BASE}/bonus/accounts/{account['id']}/spend",
        json={
            "accountId": account["id"],
            "categoryId": cafe["id"],
            "money": "100",
            "points": 40,
            "occurredAt": _today_at(12),
        },
        headers=auth_headers,
    )
    assert spend.status_code == 201, spend.text
    assert spend.json()["pointsBalance"] == 60
    assert _points(db_session, program.id) == 60

    detail = client.get(f"{BASE}/bonus/accounts/{account['id']}", headers=auth_headers).json()
    assert detail["pointsBalance"] == 60
    assert sorted(row["type"] for row in detail["history"]) == ["adjustment", "redemption"]


def test_bonus_adjust_requires_program_and_isolation(
    client, auth_headers, second_user_headers, auth_user, db_session
):
    account = _api_account(client, auth_headers)

    # Без программы — 404
    no_program = _adjust(client, auth_headers, account["id"], 100)
    assert no_program.status_code == 404
    assert "Бонусная программа не найдена" in no_program.json()["detail"]

    program = _bonus_account(db_session, auth_user.id, account["id"])
    assert _adjust(client, auth_headers, account["id"], 100).status_code == 201

    # Чужой счёт — 404, баланс владельца не меняется
    foreign = _adjust(client, second_user_headers, account["id"], 500)
    assert foreign.status_code == 404
    assert _points(db_session, program.id) == 100


def test_bonus_transaction_adjustment_check(db_session, auth_user):
    """CHECK-и: отрицательные баллы — только у adjustment, типы ограничены."""
    account = _account(db_session, auth_user.id)
    bonus = _bonus_account(db_session, auth_user.id, account.id)

    adjustment = BonusTransaction(
        user_id=auth_user.id,
        bonus_account_id=bonus.id,
        type="adjustment",
        points=-100,
        source="manual",
        comment="Списание",
        date=date(2026, 12, 15),
    )
    db_session.add(adjustment)
    db_session.commit()
    db_session.refresh(adjustment)
    assert adjustment.points == -100
    assert adjustment.comment == "Списание"

    # Списание (redemption) с отрицательными баллами — нарушение CHECK
    bad_points = BonusTransaction(
        user_id=auth_user.id,
        bonus_account_id=bonus.id,
        type="redemption",
        points=-5,
        source="discount",
        date=date(2026, 12, 16),
    )
    db_session.add(bad_points)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Неизвестный тип — нарушение CHECK
    bad_type = BonusTransaction(
        user_id=auth_user.id,
        bonus_account_id=bonus.id,
        type="unknown",
        points=5,
        source="manual",
        date=date(2026, 12, 16),
    )
    db_session.add(bad_type)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
