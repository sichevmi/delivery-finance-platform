"""Тесты «Кредитной карты»: календарь выписки/платежа, грейс, выписки и лимит переводов.

Часть 1 — чистая логика модуля ``credit_card`` (без БД и HTTP).
Часть 2 — API: создание/валидации, долг и доступный лимит, грейс, лимит переводов,
детали карты.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from app.modules.accounting import credit_card as cc

D = Decimal

BASE = "/api/v1/accounting"


def _entry(day: date, amount: str) -> cc.CreditEntry:
    return cc.CreditEntry(occurred_on=day, amount=D(amount))


# ============================================================
# КАЛЕНДАРЬ: РАСЧЁТНЫЙ МЕСЯЦ 8–7, ВЫПИСКА 8-е, ПЛАТЁЖ 1-е
# ============================================================


def test_period_bounds_is_8_to_7():
    assert cc.period_bounds(date(2026, 12, 29)) == (date(2026, 12, 8), date(2027, 1, 7))
    assert cc.period_bounds(date(2026, 11, 8)) == (date(2026, 11, 8), date(2026, 12, 7))
    assert cc.period_bounds(date(2026, 12, 7)) == (date(2026, 11, 8), date(2026, 12, 7))


def test_statement_for_operation():
    # операции 8 … 7 попадают в выписку 8-го следующего месяца
    assert cc.statement_for_operation(date(2026, 11, 8)) == date(2026, 12, 8)
    assert cc.statement_for_operation(date(2026, 12, 7)) == date(2026, 12, 8)
    assert cc.statement_for_operation(date(2026, 12, 8)) == date(2027, 1, 8)


def test_payment_due_date_is_first_of_next_month():
    assert cc.payment_due_date(date(2026, 12, 8)) == date(2027, 1, 1)
    assert cc.payment_due_date(date(2026, 1, 8)) == date(2026, 2, 1)


def test_grace_days_bounds():
    # первый день расчётного месяца — максимальный грейс, последний — минимальный
    assert cc.grace_days(date(2026, 11, 8)) == 54
    assert cc.grace_days(date(2026, 12, 7)) == 25
    assert cc.grace_days(date(2026, 12, 8)) == 55


def test_last_and_next_statement_dates():
    assert cc.last_statement_date(date(2026, 12, 29)) == date(2026, 12, 8)
    assert cc.last_statement_date(date(2026, 12, 7)) == date(2026, 11, 8)
    assert cc.next_statement_date(date(2026, 12, 29)) == date(2027, 1, 8)
    assert cc.next_statement_date(date(2026, 12, 7)) == date(2026, 12, 8)


def test_next_payment_date_skips_passed_due():
    assert cc.next_payment_date(date(2026, 12, 29)) == date(2027, 1, 1)
    assert cc.next_payment_date(date(2027, 1, 1)) == date(2027, 1, 1)
    assert cc.next_payment_date(date(2027, 1, 2)) == date(2027, 2, 1)
    assert cc.next_payment_date(date(2027, 1, 7)) == date(2027, 2, 1)


# ============================================================
# ВЫПИСКИ: СТАТУСЫ, FIFO-ПОГАШЕНИЕ, ГРЕЙС СГОРЕЛ
# ============================================================


def test_purchases_fall_into_statement_and_are_pending():
    statements = cc.compute_statements(
        [_entry(date(2026, 11, 10), "500"), _entry(date(2026, 11, 20), "300")],
        [],
        date(2026, 12, 29),
    )
    assert len(statements) == 1
    statement = statements[0]
    assert statement.statement_date == date(2026, 12, 8)
    assert statement.payment_due_date == date(2027, 1, 1)
    assert statement.charged == D("800.00")
    assert statement.outstanding == D("800.00")
    assert statement.status == cc.PENDING


def test_repayment_closes_statement():
    statements = cc.compute_statements(
        [_entry(date(2026, 11, 10), "800")],
        [_entry(date(2026, 12, 20), "800")],
        date(2026, 12, 29),
    )
    statement = statements[0]
    assert statement.repaid == D("800.00")
    assert statement.repaid_on_time == D("800.00")
    assert statement.outstanding == D("0.00")
    assert statement.status == cc.PAID


def test_partial_repayment_burns_after_payment_date():
    charges = [_entry(date(2026, 11, 10), "800")]
    repayments = [_entry(date(2026, 12, 20), "500")]
    # до 1-го числа — ещё pending
    pending = cc.compute_statements(charges, repayments, date(2026, 12, 29))
    assert pending[0].status == cc.PENDING
    assert pending[0].outstanding == D("300.00")
    # после 1-го — грейс сгорел
    burned = cc.compute_statements(charges, repayments, date(2027, 1, 2))
    assert burned[0].status == cc.BURNED
    assert burned[0].outstanding == D("300.00")


def test_late_full_repayment_still_marks_grace_burned():
    statements = cc.compute_statements(
        [_entry(date(2026, 11, 10), "800")],
        [_entry(date(2027, 1, 5), "800")],
        date(2027, 1, 10),
    )
    statement = statements[0]
    assert statement.outstanding == D("0.00")
    assert statement.repaid == D("800.00")
    assert statement.repaid_on_time == D("0.00")
    assert statement.status == cc.BURNED


def test_repayments_are_applied_fifo_across_statements():
    charges = [
        _entry(date(2026, 11, 10), "100"),  # выписка 8 дек
        _entry(date(2026, 12, 10), "200"),  # выписка 8 янв
    ]
    repayments = [_entry(date(2026, 12, 20), "100")]
    statements = cc.compute_statements(charges, repayments, date(2026, 12, 29))
    assert [item.statement_date for item in statements] == [
        date(2026, 12, 8),
        date(2027, 1, 8),
    ]
    assert statements[0].outstanding == D("0.00")
    assert statements[0].status == cc.PAID
    assert statements[1].outstanding == D("200.00")
    assert statements[1].status == cc.PENDING


# ============================================================
# СВОДКА ПО КАРТЕ: ДОЛГ, БЛИЖАЙШИЙ ПЛАТЁЖ, ФЛАГ ГРЕЙСА
# ============================================================


def test_snapshot_debt_and_nearest_payment():
    snapshot = cc.credit_snapshot(
        [_entry(date(2026, 11, 10), "1000"), _entry(date(2026, 12, 10), "500")],
        [],
        date(2026, 12, 29),
    )
    assert snapshot.debt == D("1500.00")
    # ближайший платёж — 1 янв по выписке 8 дек (вторая выписка — 8 янв, срок 1 фев)
    assert snapshot.next_payment_due_date == date(2027, 1, 1)
    assert snapshot.next_payment_amount == D("1000.00")
    assert snapshot.grace_days_left == 3
    assert snapshot.grace_burned is False
    assert [item.statement_date for item in snapshot.statements] == [
        date(2026, 12, 8),
        date(2027, 1, 8),
    ]


def test_snapshot_without_operations_uses_calendar_due_date():
    snapshot = cc.credit_snapshot([], [], date(2026, 12, 29))
    assert snapshot.debt == D("0.00")
    assert snapshot.next_payment_due_date == date(2027, 1, 1)
    assert snapshot.next_payment_amount == D("0.00")
    assert snapshot.grace_days_left == 3
    assert snapshot.grace_burned is False
    assert snapshot.statements == []


def test_snapshot_flags_burned_grace_and_moves_payment_to_next_month():
    snapshot = cc.credit_snapshot(
        [_entry(date(2026, 11, 10), "800")],
        [_entry(date(2026, 12, 20), "500")],
        date(2027, 1, 5),
    )
    assert snapshot.grace_burned is True
    assert snapshot.debt == D("300.00")
    # срок 1 янв уже прошёл — ближайший платёж 1 фев, к нему всё непогашенное
    assert snapshot.next_payment_due_date == date(2027, 2, 1)
    assert snapshot.next_payment_amount == D("300.00")
    assert snapshot.grace_days_left == 27


def test_snapshot_overpayment_does_not_make_debt_negative():
    snapshot = cc.credit_snapshot(
        [_entry(date(2026, 11, 10), "500")],
        [_entry(date(2026, 12, 20), "700")],
        date(2026, 12, 29),
    )
    assert snapshot.debt == D("0.00")
    assert snapshot.statements[0].outstanding == D("0.00")
    assert snapshot.statements[0].status == cc.PAID
    assert snapshot.grace_burned is False


def test_credit_available_may_go_negative():
    assert cc.credit_available(D("100000"), D("15000")) == D("85000.00")
    assert cc.credit_available(D("1000"), D("1500")) == D("-500.00")
    assert cc.credit_available(None, D("0")) is None


# ============================================================
# ЛИМИТ ПЕРЕВОДОВ ЗА РАСЧЁТНЫЙ МЕСЯЦ (8–7)
# ============================================================


def test_transfer_limit_counts_only_current_period():
    today = date(2026, 12, 29)  # расчётный месяц 8 дек – 7 янв
    transfers = [
        _entry(date(2026, 12, 7), "100"),  # прошлый период
        _entry(date(2026, 12, 8), "200"),  # текущий
        _entry(date(2027, 1, 7), "300"),  # текущий
        _entry(date(2027, 1, 8), "400"),  # следующий
    ]
    spent, remaining, progress = cc.transfer_limit_state(transfers, D("1000"), today)
    assert spent == D("500.00")
    assert remaining == D("500.00")
    assert progress == 50.0


def test_transfer_limit_overflow_is_allowed():
    spent, remaining, progress = cc.transfer_limit_state(
        [_entry(date(2026, 12, 10), "1500")], D("1000"), date(2026, 12, 29)
    )
    assert spent == D("1500.00")
    assert remaining == D("0.00")
    assert progress == 150.0


def test_transfer_limit_can_be_not_set():
    spent, remaining, progress = cc.transfer_limit_state(
        [_entry(date(2026, 12, 10), "700")], None, date(2026, 12, 29)
    )
    assert spent == D("700.00")
    assert remaining is None
    assert progress is None


def test_transfer_limit_zero_has_no_progress():
    spent, remaining, progress = cc.transfer_limit_state(
        [_entry(date(2026, 12, 10), "700")], D("0"), date(2026, 12, 29)
    )
    assert spent == D("700.00")
    assert remaining == D("0.00")
    assert progress is None


# ============================================================
# API: ХЕЛПЕРЫ
# ============================================================


def _today() -> date:
    """Текущая дата UTC — как ``services._today()`` (грейс считаем от неё)."""
    return datetime.utcnow().date()


def _create_account(client, headers, name="Счёт", type_="cash", **kwargs):
    payload = {"name": name, "type": type_}
    payload.update(kwargs)
    response = client.post(f"{BASE}/accounts", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _credit_card(client, headers, **kwargs):
    kwargs.setdefault("creditLimit", "100000.00")
    return _create_account(
        client,
        headers,
        name=kwargs.pop("name", "Кредитка"),
        type_="credit_card",
        **kwargs,
    )


def _accounts(client, headers):
    response = client.get(f"{BASE}/accounts", headers=headers)
    assert response.status_code == 200, response.text
    return {item["id"]: item for item in response.json()}


def _category(client, headers, kind="expense"):
    response = client.get(f"{BASE}/categories", params={"kind": kind}, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()[0]


def _expense(client, headers, account_id, category_id, amount, occurred_on):
    response = client.post(
        f"{BASE}/transactions",
        json={
            "accountId": account_id,
            "categoryId": category_id,
            "amount": str(amount),
            "occurredAt": f"{occurred_on.isoformat()}T12:00:00",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def _transfer(client, headers, from_id, to_id, amount, occurred_on):
    response = client.post(
        f"{BASE}/transfers",
        json={
            "fromAccountId": from_id,
            "toAccountId": to_id,
            "amount": str(amount),
            "occurredAt": f"{occurred_on.isoformat()}T12:00:00",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def _detail(client, headers, account_id):
    response = client.get(f"{BASE}/credit-card/{account_id}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


# ============================================================
# API: СОЗДАНИЕ И ВАЛИДАЦИИ
# ============================================================


def test_credit_card_create_defaults_and_available(client, auth_headers):
    today = _today()
    card = _credit_card(client, auth_headers, creditLimit="100000.00", transferLimit="30000.00")

    # Условия грейса фиксированы: выписка 8-е, платёж 1-е, грейс 55 дней
    assert card["statementDay"] == 8
    assert card["paymentDay"] == 1
    assert card["gracePeriodDays"] == 55
    assert D(card["creditLimit"]) == D("100000.00")
    assert D(card["transferLimit"]) == D("30000.00")

    # Долга нет: доступен весь лимит, переводы не тратились
    assert D(card["debt"]) == D("0.00")
    assert D(card["available"]) == D("100000.00")
    assert D(card["transferLimitSpent"]) == D("0.00")
    assert D(card["transferLimitRemaining"]) == D("30000.00")
    assert card["transferLimitProgress"] == 0.0

    # Календарь: выписка (8-е), ближайший платёж (1-е), дней до платежа
    assert card["statementDate"] == cc.last_statement_date(today).isoformat()
    assert card["nearestPaymentDate"] == cc.next_payment_date(today).isoformat()
    assert card["graceDaysLeft"] == (cc.next_payment_date(today) - today).days
    assert card["graceBurned"] is False


def test_credit_card_without_credit_limit_is_rejected(client, auth_headers):
    response = client.post(
        f"{BASE}/accounts",
        json={"name": "Кредитка", "type": "credit_card"},
        headers=auth_headers,
    )
    assert response.status_code == 400


def test_credit_card_fixed_statement_and_payment_days(client, auth_headers):
    for payload in (
        {"creditLimit": "100000.00", "statementDay": 5},
        {"creditLimit": "100000.00", "paymentDay": 10},
    ):
        response = client.post(
            f"{BASE}/accounts",
            json={"name": "Кредитка", "type": "credit_card", **payload},
            headers=auth_headers,
        )
        assert response.status_code == 400, response.text

    # Обратная сторона: те же поля у обычного счёта / сплита — тоже 400
    response = client.post(
        f"{BASE}/accounts",
        json={"name": "Наличные", "type": "cash", "transferLimit": "5000.00"},
        headers=auth_headers,
    )
    assert response.status_code == 400

    split_account = _create_account(
        client, auth_headers, name="Сплит", type_="split", creditLimit="10000.00"
    )
    for payload in (
        {"statementDay": 8},
        {"paymentDay": 1},
        {"gracePeriodDays": 55},
        {"transferLimit": "5000.00"},
    ):
        response = client.patch(
            f"{BASE}/accounts/{split_account['id']}", json=payload, headers=auth_headers
        )
        assert response.status_code == 400, response.text


def test_credit_card_payment_account_validation(client, auth_headers):
    cash = _create_account(client, auth_headers, name="Наличные")
    card = _credit_card(client, auth_headers, paymentAccountId=cash["id"])
    assert card["paymentAccountId"] == cash["id"]

    # Счёт для платежей не может совпадать с самой картой
    response = client.patch(
        f"{BASE}/accounts/{card['id']}",
        json={"paymentAccountId": card["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 400

    # ... и не может быть сплит-счётом
    split_account = _create_account(
        client, auth_headers, name="Сплит", type_="split", creditLimit="10000.00"
    )
    response = client.patch(
        f"{BASE}/accounts/{card['id']}",
        json={"paymentAccountId": split_account["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 400

    # Несуществующий счёт — 404
    response = client.patch(
        f"{BASE}/accounts/{card['id']}",
        json={"paymentAccountId": 999999},
        headers=auth_headers,
    )
    assert response.status_code == 404


# ============================================================
# API: ДОЛГ, ДОСТУПНЫЙ ЛИМИТ, ЛИМИТ ПЕРЕВОДОВ
# ============================================================


def test_credit_card_expense_grows_debt_and_reduces_available(client, auth_headers):
    today = _today()
    card = _credit_card(client, auth_headers, creditLimit="100000.00")
    category = _category(client, auth_headers, kind="expense")

    _expense(client, auth_headers, card["id"], category["id"], "15000.00", today)

    updated = _accounts(client, auth_headers)[card["id"]]
    assert D(updated["debt"]) == D("15000.00")
    assert D(updated["available"]) == D("85000.00")
    assert D(updated["balance"]) == D("-15000.00")

    # Превышение лимита не блокирует покупку: available уходит в минус
    _expense(client, auth_headers, card["id"], category["id"], "90000.00", today)
    updated = _accounts(client, auth_headers)[card["id"]]
    assert D(updated["debt"]) == D("105000.00")
    assert D(updated["available"]) == D("-5000.00")


def test_credit_card_ignores_initial_balance(client, auth_headers):
    """Начальный остаток для кредитной карты не используется: баланс = минус долг."""
    today = _today()
    card = _credit_card(client, auth_headers, creditLimit="100000.00", initialBalance="170232.14")

    # Присланный initialBalance игнорируется — счёт открывается без денег
    assert D(card["initialBalance"]) == D("0.00")
    assert D(card["balance"]) == D("0.00")
    assert D(card["debt"]) == D("0.00")
    assert D(card["available"]) == D("100000.00")

    category = _category(client, auth_headers, kind="expense")
    _expense(client, auth_headers, card["id"], category["id"], "15000.00", today)

    updated = _accounts(client, auth_headers)[card["id"]]
    assert D(updated["initialBalance"]) == D("0.00")
    assert D(updated["debt"]) == D("15000.00")
    assert D(updated["balance"]) == D("-15000.00")
    assert D(updated["available"]) == D("85000.00")

    # PATCH не возвращает начальный остаток
    patched = client.patch(
        f"{BASE}/accounts/{card['id']}",
        json={"initialBalance": "999.99"},
        headers=auth_headers,
    )
    assert patched.status_code == 200, patched.text
    assert D(patched.json()["initialBalance"]) == D("0.00")
    assert D(patched.json()["balance"]) == D("-15000.00")


def test_credit_card_transfer_from_card_is_spend_in_grace(client, auth_headers):
    today = _today()
    card = _credit_card(client, auth_headers, creditLimit="100000.00", transferLimit="30000.00")
    cash = _create_account(client, auth_headers, name="Наличные")

    _transfer(client, auth_headers, card["id"], cash["id"], "10000.00", today)

    accounts = _accounts(client, auth_headers)
    updated = accounts[card["id"]]
    # Перевод С карты — трата: долг растёт, лимит переводов расходуется
    assert D(updated["debt"]) == D("10000.00")
    assert D(updated["available"]) == D("90000.00")
    assert D(updated["transferLimitSpent"]) == D("10000.00")
    assert D(updated["transferLimitRemaining"]) == D("20000.00")
    assert updated["transferLimitProgress"] == pytest.approx(10000 / 30000 * 100)
    # Получатель перевода получил деньги
    assert D(accounts[cash["id"]]["balance"]) == D("10000.00")
    # У обычных счетов полей кредитной карты нет
    assert accounts[cash["id"]]["graceBurned"] is None
    assert accounts[cash["id"]]["transferLimitSpent"] is None


def test_credit_card_transfer_to_card_is_repayment(client, auth_headers):
    today = _today()
    card = _credit_card(client, auth_headers, creditLimit="100000.00", transferLimit="30000.00")
    cash = _create_account(client, auth_headers, name="Наличные", initialBalance="20000.00")
    category = _category(client, auth_headers, kind="expense")
    _expense(client, auth_headers, card["id"], category["id"], "15000.00", today)

    _transfer(client, auth_headers, cash["id"], card["id"], "12000.00", today)

    accounts = _accounts(client, auth_headers)
    updated = accounts[card["id"]]
    # Перевод НА карту — погашение: долг падает, доступный лимит растёт,
    # лимит переводов при этом не расходуется
    assert D(updated["debt"]) == D("3000.00")
    assert D(updated["available"]) == D("97000.00")
    assert D(updated["transferLimitSpent"]) == D("0.00")
    assert D(updated["transferLimitRemaining"]) == D("30000.00")
    assert D(accounts[cash["id"]]["balance"]) == D("8000.00")


def test_credit_card_transfer_limit_overflow_is_not_blocked(client, auth_headers):
    today = _today()
    card = _credit_card(client, auth_headers, creditLimit="100000.00", transferLimit="10000.00")
    cash = _create_account(client, auth_headers, name="Наличные")

    # Лимит не блокирует перевод — операция проходит, прогресс > 100%
    _transfer(client, auth_headers, card["id"], cash["id"], "15000.00", today)

    updated = _accounts(client, auth_headers)[card["id"]]
    assert D(updated["transferLimitSpent"]) == D("15000.00")
    assert D(updated["transferLimitRemaining"]) == D("0.00")
    assert updated["transferLimitProgress"] == 150.0


def test_credit_card_transfer_limit_is_editable(client, auth_headers):
    today = _today()
    card = _credit_card(client, auth_headers, creditLimit="100000.00", transferLimit="10000.00")
    cash = _create_account(client, auth_headers, name="Наличные")
    _transfer(client, auth_headers, card["id"], cash["id"], "6000.00", today)

    response = client.patch(
        f"{BASE}/accounts/{card['id']}",
        json={"transferLimit": "20000.00"},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    updated = response.json()
    assert D(updated["transferLimit"]) == D("20000.00")
    assert D(updated["transferLimitSpent"]) == D("6000.00")
    assert D(updated["transferLimitRemaining"]) == D("14000.00")
    assert updated["transferLimitProgress"] == 30.0

    # Лимит можно снять (null) — прогресс не считается
    response = client.patch(
        f"{BASE}/accounts/{card['id']}",
        json={"transferLimit": None},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["transferLimit"] is None
    assert updated["transferLimitRemaining"] is None
    assert updated["transferLimitProgress"] is None
    assert D(updated["transferLimitSpent"]) == D("6000.00")


# ============================================================
# API: ДЕТАЛИ КАРТЫ И ГРЕЙС СГОРЕЛ
# ============================================================


def _period_start_back(periods: int) -> date:
    """Начало расчётного месяца (8-е) на ``periods`` месяцев назад от текущего."""
    start = cc.period_start(_today())
    for _ in range(periods):
        start = cc.period_start(start - timedelta(days=1))
    return start


def test_credit_card_detail_endpoint(client, auth_headers):
    today = _today()
    card = _credit_card(client, auth_headers, creditLimit="100000.00", transferLimit="30000.00")
    cash = _create_account(client, auth_headers, name="Наличные")
    category = _category(client, auth_headers, kind="expense")

    _expense(client, auth_headers, card["id"], category["id"], "2000.00", today)
    _transfer(client, auth_headers, card["id"], cash["id"], "1000.00", today)

    detail = _detail(client, auth_headers, card["id"])
    start, end = cc.period_bounds(today)
    assert detail["periodStart"] == start.isoformat()
    assert detail["periodEnd"] == end.isoformat()
    assert detail["nextStatementDate"] == cc.next_statement_date(today).isoformat()
    assert D(detail["account"]["debt"]) == D("3000.00")

    # Траты: покупка + перевод С карты, каждая со своим грейсом и статусом
    charges = {item["kind"]: item for item in detail["charges"]}
    assert set(charges) == {"expense", "transfer"}
    expected_statement = cc.statement_for_operation(today)
    for charge in detail["charges"]:
        assert charge["statementDate"] == expected_statement.isoformat()
        assert charge["paymentDueDate"] == cc.payment_due_date(expected_statement).isoformat()
        assert charge["graceDays"] == cc.grace_days(today)
        assert charge["status"] == cc.PENDING
        assert charge["inCurrentPeriod"] is True
    assert D(charges["expense"]["amount"]) == D("2000.00")
    assert charges["expense"]["categoryName"] == category["name"]
    assert charges["transfer"]["toAccountId"] == cash["id"]
    assert charges["transfer"]["toAccountName"] == "Наличные"

    # Выписка одна: 2000 (покупка) + 1000 (перевод)
    assert len(detail["statements"]) == 1
    statement = detail["statements"][0]
    assert statement["statementDate"] == expected_statement.isoformat()
    assert D(statement["charged"]) == D("3000.00")
    assert D(statement["outstanding"]) == D("3000.00")
    assert statement["status"] == cc.PENDING

    # Будущий платёж — та же выписка (срок 1-е, долг 3000)
    assert len(detail["upcomingPayments"]) == 1
    upcoming = detail["upcomingPayments"][0]
    assert upcoming["statementDate"] == expected_statement.isoformat()
    assert D(upcoming["outstanding"]) == D("3000.00")

    # Операции по карте: покупка и перевод
    assert len(detail["operations"]) == 2
    assert {item["kind"] for item in detail["operations"]} == {"expense", "transfer"}


def test_credit_card_detail_requires_credit_card(client, auth_headers):
    cash = _create_account(client, auth_headers, name="Наличные")
    response = client.get(f"{BASE}/credit-card/{cash['id']}", headers=auth_headers)
    assert response.status_code == 400

    response = client.get(f"{BASE}/credit-card/999999", headers=auth_headers)
    assert response.status_code == 404


def test_credit_card_detail_isolation(client, auth_headers, second_user_headers):
    card = _credit_card(client, auth_headers)
    response = client.get(f"{BASE}/credit-card/{card['id']}", headers=second_user_headers)
    assert response.status_code == 404


def test_credit_card_grace_burned_when_statement_not_paid(client, auth_headers):
    # Трата в позапрошлом расчётном месяце: её выписка — 8-е прошлого месяца,
    # срок платежа — 1-е текущего месяца, он уже прошёл
    old_period = _period_start_back(2)
    card = _credit_card(client, auth_headers, creditLimit="100000.00")
    category = _category(client, auth_headers, kind="expense")

    _expense(
        client,
        auth_headers,
        card["id"],
        category["id"],
        "1000.00",
        old_period + timedelta(days=2),
    )
    _expense(client, auth_headers, card["id"], category["id"], "500.00", _today())

    updated = _accounts(client, auth_headers)[card["id"]]
    assert updated["graceBurned"] is True
    assert D(updated["debt"]) == D("1500.00")

    detail = _detail(client, auth_headers, card["id"])
    burned = [item for item in detail["statements"] if item["status"] == cc.BURNED]
    assert len(burned) == 1
    assert D(burned[0]["outstanding"]) == D("1000.00")
    # Трата сгоревшей выписки помечена статусом «грейс сгорел» и не в текущем периоде
    old_charge = [item for item in detail["charges"] if D(item["amount"]) == D("1000.00")][0]
    assert old_charge["status"] == cc.BURNED
    assert old_charge["inCurrentPeriod"] is False
    # Непогашенные выписки попадают в будущие платежи
    assert detail["upcomingPayments"]


def test_credit_card_grace_not_burned_when_paid_on_time(client, auth_headers):
    old_period = _period_start_back(2)
    card = _credit_card(client, auth_headers, creditLimit="100000.00")
    cash = _create_account(client, auth_headers, name="Наличные", initialBalance="5000.00")
    category = _category(client, auth_headers, kind="expense")

    _expense(
        client,
        auth_headers,
        card["id"],
        category["id"],
        "1000.00",
        old_period + timedelta(days=2),
    )
    # Погашение переводом НА карту до даты платежа (1-е текущего месяца)
    _transfer(
        client,
        auth_headers,
        cash["id"],
        card["id"],
        "1000.00",
        old_period + timedelta(days=10),
    )

    updated = _accounts(client, auth_headers)[card["id"]]
    assert updated["graceBurned"] is False
    assert D(updated["debt"]) == D("0.00")

    statement = _detail(client, auth_headers, card["id"])["statements"][0]
    assert statement["status"] == cc.PAID
    assert D(statement["repaidOnTime"]) == D("1000.00")
    assert D(statement["outstanding"]) == D("0.00")


def test_credit_card_type_change_sets_and_clears_terms(client, auth_headers):
    plain = _create_account(client, auth_headers, name="Карта", type_="card")

    response = client.patch(
        f"{BASE}/accounts/{plain['id']}",
        json={"type": "credit_card", "creditLimit": "50000.00", "transferLimit": "5000.00"},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    card = response.json()
    assert card["type"] == "credit_card"
    assert card["statementDay"] == 8
    assert card["paymentDay"] == 1
    assert card["gracePeriodDays"] == 55
    assert D(card["available"]) == D("50000.00")

    # Назад в обычную карту: лимит и условия кредитной карты очищаются
    response = client.patch(
        f"{BASE}/accounts/{plain['id']}", json={"type": "card"}, headers=auth_headers
    )
    assert response.status_code == 200, response.text
    plain_card = response.json()
    assert plain_card["type"] == "card"
    assert plain_card["creditLimit"] is None
    assert plain_card["statementDay"] is None
    assert plain_card["paymentDay"] is None
    assert plain_card["gracePeriodDays"] is None
    assert plain_card["transferLimit"] is None
    assert plain_card["debt"] is None
    assert plain_card["available"] is None
