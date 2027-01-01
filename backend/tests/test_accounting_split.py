"""Тесты «Сплита»: чистая логика графика и API покупок/платежей."""

from datetime import date, datetime
from decimal import Decimal

import pytest
from app.modules.accounting import split

BASE = "/api/v1/accounting"


def _d(value) -> Decimal:
    return Decimal(str(value))


# ============================================================
# ДЕФОЛТНАЯ ДАТА ПЕРВОГО ПЛАТЕЖА
# ============================================================


def test_default_first_payment_monthly_is_next_first():
    assert split.default_first_payment_date(date(2026, 1, 5), "monthly") == date(2026, 2, 1)
    # Покупка 1-го числа → 1-е СЛЕДУЮЩЕГО месяца (строго после покупки)
    assert split.default_first_payment_date(date(2026, 1, 1), "monthly") == date(2026, 2, 1)
    assert split.default_first_payment_date(date(2026, 12, 15), "monthly") == date(2027, 1, 1)


def test_default_first_payment_biweekly_is_next_1_or_16():
    # Покупка 1-го → 16-е того же месяца
    assert split.default_first_payment_date(date(2026, 1, 1), "biweekly") == date(2026, 1, 16)
    assert split.default_first_payment_date(date(2026, 1, 10), "biweekly") == date(2026, 1, 16)
    # Покупка 16-го → 1-е следующего месяца
    assert split.default_first_payment_date(date(2026, 1, 16), "biweekly") == date(2026, 2, 1)
    assert split.default_first_payment_date(date(2026, 1, 20), "biweekly") == date(2026, 2, 1)
    assert split.default_first_payment_date(date(2026, 12, 20), "biweekly") == date(2027, 1, 1)


# ============================================================
# ГРАФИК
# ============================================================


def test_payments_count():
    assert split.payments_count(2, "monthly") == 2
    assert split.payments_count(24, "monthly") == 24
    assert split.payments_count(2, "biweekly") == 4


def test_build_schedule_monthly_equal_payments():
    schedule = split.build_schedule(Decimal("10000.00"), 4, "monthly", date(2026, 2, 1))
    assert [item["due_date"] for item in schedule] == [
        date(2026, 2, 1),
        date(2026, 3, 1),
        date(2026, 4, 1),
        date(2026, 5, 1),
    ]
    assert [item["amount"] for item in schedule] == [Decimal("2500.00")] * 4
    assert sum(item["amount"] for item in schedule) == Decimal("10000.00")


def test_build_schedule_biweekly_two_months():
    schedule = split.build_schedule(Decimal("8000.00"), 2, "biweekly", date(2026, 1, 16))
    assert [item["due_date"] for item in schedule] == [
        date(2026, 1, 16),
        date(2026, 2, 1),
        date(2026, 2, 16),
        date(2026, 3, 1),
    ]
    assert [item["amount"] for item in schedule] == [Decimal("2000.00")] * 4


def test_schedule_tail_penny_goes_to_last_payment():
    schedule = split.build_schedule(Decimal("1000.00"), 12, "monthly", date(2026, 2, 1))
    amounts = [item["amount"] for item in schedule]
    assert amounts[0] == Decimal("83.33")
    assert amounts[-1] == Decimal("83.37")
    assert sum(amounts) == Decimal("1000.00")


def test_schedule_month_end_is_clamped():
    # Первый платёж 31-го числа → в коротких месяцах последний день месяца
    schedule = split.build_schedule(Decimal("300.00"), 4, "monthly", date(2026, 1, 31))
    assert [item["due_date"] for item in schedule] == [
        date(2026, 1, 31),
        date(2026, 2, 28),
        date(2026, 3, 31),
        date(2026, 4, 30),
    ]


def test_redistribute_keeps_total_and_puts_tail_last():
    amounts = split.redistribute(Decimal("1000.00"), 3)
    assert amounts == [Decimal("333.33"), Decimal("333.33"), Decimal("333.34")]


def test_allocate_paid_amounts_overpay_goes_to_last_row():
    assert split.allocate_paid_amounts([Decimal("2000.00")], Decimal("2500.00")) == [
        Decimal("2500.00")
    ]
    assert split.allocate_paid_amounts(
        [Decimal("2000.00"), Decimal("2000.00")], Decimal("3500.00")
    ) == [Decimal("2000.00"), Decimal("1500.00")]


def test_allocate_paid_amounts_underpay_takes_from_last_row():
    assert split.allocate_paid_amounts(
        [Decimal("2000.00"), Decimal("2000.00")], Decimal("3000.00")
    ) == [Decimal("2000.00"), Decimal("1000.00")]
    # Суммы не хватает даже на копейку в каждой строке
    with pytest.raises(ValueError):
        split.allocate_paid_amounts([Decimal("2000.00")], Decimal("0.00"))


def test_apply_amount_delta_moves_tail():
    rows = [Decimal("2000.00"), Decimal("2000.00"), Decimal("2000.00")]
    # Переплата гасит последние строки каскадом
    assert split.apply_amount_delta(rows, Decimal("2500.00")) == [
        Decimal("2000.00"),
        Decimal("1500.00"),
        Decimal("0.00"),
    ]
    # Недоплата увеличивает последнюю строку
    assert split.apply_amount_delta(rows, Decimal("-500.00")) == [
        Decimal("2000.00"),
        Decimal("2000.00"),
        Decimal("2500.00"),
    ]
    assert split.apply_amount_delta(rows, Decimal("0.00")) == rows
    # Переплата больше остатка и недоплата без pending-строк — ошибки
    with pytest.raises(ValueError):
        split.apply_amount_delta(rows, Decimal("7000.00"))
    with pytest.raises(ValueError):
        split.apply_amount_delta([], Decimal("-1.00"))


def test_validate_params_rejects_bad_term_and_frequency():
    with pytest.raises(ValueError):
        split.validate_params(3, "monthly")
    with pytest.raises(ValueError):
        split.validate_params(4, "biweekly")
    with pytest.raises(ValueError):
        split.validate_params(2, "weekly")
    split.validate_params(2, "biweekly")
    split.validate_params(24, "monthly")


def test_preview_uses_purchase_date_default_and_zero_overpay():
    result = split.preview(Decimal("7744.00"), 4, "monthly", purchase_date=date(2026, 1, 5))
    assert result["first_payment_date"] == date(2026, 2, 1)
    assert result["payments_count"] == 4
    assert result["payment_amount"] == Decimal("1936.00")
    assert result["total"] == Decimal("7744.00")
    assert result["overpay"] == Decimal("0.00")
    assert len(result["schedule"]) == 4


def test_preview_respects_manual_first_payment_date():
    result = split.preview(
        Decimal("1000.00"),
        2,
        "biweekly",
        purchase_date=date(2026, 1, 5),
        first_payment_date=date(2026, 1, 20),
    )
    assert result["first_payment_date"] == date(2026, 1, 20)
    assert [item["due_date"] for item in result["schedule"]] == [
        date(2026, 1, 20),
        date(2026, 2, 1),
        date(2026, 2, 16),
        date(2026, 3, 1),
    ]


# ============================================================
# API: СЧЁТ «СПЛИТ», ПОКУПКИ, ПЛАТЕЖИ
# ============================================================


def _today() -> date:
    """Текущая дата UTC — как ``split._today()`` (график строим относительно неё)."""
    return datetime.utcnow().date()


def _create_account(client, headers, name, type_, **kwargs):
    payload = {"name": name, "type": type_}
    payload.update(kwargs)
    response = client.post(f"{BASE}/accounts", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _create_split_account(client, headers, credit_limit="10000.00", **kwargs):
    return _create_account(
        client,
        headers,
        name=kwargs.pop("name", "Сплит"),
        type_="split",
        creditLimit=credit_limit,
        **kwargs,
    )


def _create_card(client, headers, name="Карта", initial_balance="100000.00"):
    return _create_account(client, headers, name=name, type_="card", initialBalance=initial_balance)


def _expense_category(client, headers):
    response = client.get(f"{BASE}/categories", params={"kind": "expense"}, headers=headers)
    assert response.status_code == 200, response.text
    categories = response.json()
    assert categories
    return categories[0]


def _accounts_by_id(client, headers):
    response = client.get(f"{BASE}/accounts", headers=headers)
    assert response.status_code == 200, response.text
    return {account["id"]: account for account in response.json()}


def _create_purchase(
    client,
    headers,
    account_id,
    category_id,
    amount="8000.00",
    term_months=4,
    frequency="monthly",
    purchase_date=None,
    first_payment_date=None,
):
    purchase_date = purchase_date or _today()
    payload = {
        "accountId": account_id,
        "categoryId": category_id,
        "amount": amount,
        "purchaseDate": purchase_date.isoformat(),
        "termMonths": term_months,
        "frequency": frequency,
    }
    if first_payment_date is not None:
        payload["firstPaymentDate"] = first_payment_date.isoformat()
    response = client.post(f"{BASE}/split/purchases", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_split_account_requires_credit_limit(client, auth_headers):
    # Сплит без лимита — 400
    response = client.post(
        f"{BASE}/accounts", json={"name": "Сплит", "type": "split"}, headers=auth_headers
    )
    assert response.status_code == 400

    # Лимит у обычного счёта — 400
    response = client.post(
        f"{BASE}/accounts",
        json={"name": "Карта", "type": "card", "creditLimit": "1000.00"},
        headers=auth_headers,
    )
    assert response.status_code == 400

    # Счёт для платежей: не сам сплит и не другой сплит
    card = _create_card(client, auth_headers)
    split_account = _create_split_account(client, auth_headers, paymentAccountId=card["id"])
    assert split_account["paymentAccountId"] == card["id"]
    assert _d(split_account["debt"]) == Decimal("0.00")
    assert _d(split_account["available"]) == Decimal("10000.00")

    response = client.patch(
        f"{BASE}/accounts/{split_account['id']}",
        json={"paymentAccountId": split_account["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 400

    other_split = _create_split_account(client, auth_headers, name="Сплит 2")
    response = client.patch(
        f"{BASE}/accounts/{split_account['id']}",
        json={"paymentAccountId": other_split["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 400


def test_split_preview_endpoint(client, auth_headers):
    response = client.post(
        f"{BASE}/split/preview",
        json={
            "amount": "7744.00",
            "termMonths": 4,
            "frequency": "monthly",
            "purchaseDate": "2027-01-05",
        },
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["firstPaymentDate"] == "2027-02-01"
    assert data["paymentsCount"] == 4
    assert _d(data["paymentAmount"]) == Decimal("1936.00")
    assert _d(data["overpay"]) == Decimal("0.00")
    assert len(data["schedule"]) == 4


def _pay(client, headers, payment_ids, from_account_id=None, paid_date=None, amount=None):
    """Оплата строк графика через API (плановый платёж, раньше срока или с отклонением)."""
    payload = {"paymentIds": payment_ids}
    if from_account_id is not None:
        payload["fromAccountId"] = from_account_id
    if paid_date is not None:
        payload["paidDate"] = paid_date.isoformat()
    if amount is not None:
        payload["amount"] = str(amount)
    return client.post(f"{BASE}/split/payments/pay", json=payload, headers=headers)


def _prepay(client, headers, purchase_id, amount, strategy="recalc", **kwargs):
    payload = {"amount": amount, "strategy": strategy}
    payload.update(kwargs)
    return client.post(
        f"{BASE}/split/purchases/{purchase_id}/prepay", json=payload, headers=headers
    )


def _transactions(client, headers, **params):
    response = client.get(f"{BASE}/transactions", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


# ============================================================
# API: ПОКУПКА В СПЛИТ
# ============================================================


def test_split_purchase_creates_expense_schedule_and_debt(client, auth_headers):
    account = _create_split_account(client, auth_headers)
    category = _expense_category(client, auth_headers)

    purchase = _create_purchase(
        client, auth_headers, account["id"], category["id"], amount="8000.00", term_months=4
    )

    expected_first = split.default_first_payment_date(_today(), "monthly")
    schedule = split.build_schedule(Decimal("8000.00"), 4, "monthly", expected_first)
    assert purchase["status"] == "active"
    assert purchase["firstPaymentDate"] == expected_first.isoformat()
    assert purchase["paymentsTotal"] == 4
    assert purchase["paymentsPaid"] == 0
    assert purchase["progress"] == 0.0
    assert _d(purchase["paymentAmount"]) == Decimal("2000.00")
    assert _d(purchase["paidAmount"]) == Decimal("0.00")
    assert _d(purchase["remainingAmount"]) == Decimal("8000.00")
    assert [p["dueDate"] for p in purchase["payments"]] == [
        item["due_date"].isoformat() for item in schedule
    ]
    assert [_d(p["amount"]) for p in purchase["payments"]] == [Decimal("2000.00")] * 4
    assert all(p["status"] == "pending" for p in purchase["payments"])
    assert purchase["transactionId"] is not None

    # Долг вырос, доступное уменьшилось, баланс сплит-счёта отрицательный
    accounts = _accounts_by_id(client, auth_headers)
    assert _d(accounts[account["id"]]["debt"]) == Decimal("8000.00")
    assert _d(accounts[account["id"]]["available"]) == Decimal("2000.00")
    assert _d(accounts[account["id"]]["balance"]) == Decimal("-8000.00")
    nearest_date = accounts[account["id"]]["nearestPaymentDate"]
    assert nearest_date == expected_first.isoformat()
    assert _d(accounts[account["id"]]["nearestPaymentAmount"]) == Decimal("2000.00")

    # Покупка — expense-операция на сплит-счёте с пометкой системы
    purchase_tx = _transactions(client, auth_headers, source="split_purchase")
    assert purchase_tx["total"] == 1
    tx = purchase_tx["items"][0]
    assert tx["kind"] == "expense"
    assert tx["accountId"] == account["id"]
    assert tx["categoryId"] == category["id"]
    assert tx["isSystem"] is True
    assert _d(tx["amount"]) == Decimal("8000.00")

    # Покупка попала в расходы отчёта
    summary = client.get(f"{BASE}/reports/summary", headers=auth_headers).json()
    assert _d(summary["expense"]) == Decimal("8000.00")
    assert _d(summary["income"]) == Decimal("0.00")


def test_split_purchase_validation(client, auth_headers):
    account = _create_split_account(client, auth_headers, credit_limit="5000.00")
    card = _create_card(client, auth_headers)
    expense = _expense_category(client, auth_headers)
    income = client.get(
        f"{BASE}/categories", params={"kind": "income"}, headers=auth_headers
    ).json()[0]
    today = _today()

    def _payload(**overrides):
        payload = {
            "accountId": account["id"],
            "categoryId": expense["id"],
            "amount": "1000.00",
            "purchaseDate": today.isoformat(),
            "termMonths": 4,
            "frequency": "monthly",
        }
        payload.update(overrides)
        return payload

    # Превышение лимита
    response = client.post(
        f"{BASE}/split/purchases", json=_payload(amount="5000.01"), headers=auth_headers
    )
    assert response.status_code == 400, response.text

    # Обычный счёт вместо сплит-счёта
    response = client.post(
        f"{BASE}/split/purchases", json=_payload(accountId=card["id"]), headers=auth_headers
    )
    assert response.status_code == 400

    # Доходная категория
    response = client.post(
        f"{BASE}/split/purchases", json=_payload(categoryId=income["id"]), headers=auth_headers
    )
    assert response.status_code == 400

    # Недопустимый срок / частота
    response = client.post(
        f"{BASE}/split/purchases", json=_payload(termMonths=3), headers=auth_headers
    )
    assert response.status_code == 400
    response = client.post(
        f"{BASE}/split/purchases", json=_payload(frequency="biweekly"), headers=auth_headers
    )
    assert response.status_code == 400

    # Дата первого платежа не позже даты покупки
    response = client.post(
        f"{BASE}/split/purchases",
        json=_payload(firstPaymentDate=today.isoformat()),
        headers=auth_headers,
    )
    assert response.status_code == 400

    # Ничего не создалось
    assert _d(_accounts_by_id(client, auth_headers)[account["id"]]["debt"]) == Decimal("0.00")


# ============================================================
# API: ПЛАТЕЖИ (ПЛАНОВЫЙ И ДОСРОЧНЫЙ)
# ============================================================


def test_pay_scheduled_payment_creates_transfer_and_reduces_debt(client, auth_headers):
    card = _create_card(client, auth_headers, initial_balance="100000.00")
    account = _create_split_account(
        client, auth_headers, credit_limit="10000.00", paymentAccountId=card["id"]
    )
    category = _expense_category(client, auth_headers)
    purchase = _create_purchase(
        client, auth_headers, account["id"], category["id"], amount="8000.00", term_months=4
    )
    first = purchase["payments"][0]
    due = date.fromisoformat(first["dueDate"])

    # Плановый платёж: дата оплаты = дата платежа → paidKind='scheduled'
    response = _pay(client, auth_headers, [first["id"]], paid_date=due)
    assert response.status_code == 200, response.text
    data = response.json()
    assert _d(data["amount"]) == Decimal("2000.00")
    assert data["transactionId"] is not None

    updated = data["purchase"]
    assert updated["paymentsPaid"] == 1
    assert _d(updated["paidAmount"]) == Decimal("2000.00")
    assert _d(updated["remainingAmount"]) == Decimal("6000.00")
    assert updated["progress"] == 25.0
    paid_row = updated["payments"][0]
    assert paid_row["paid"] is True
    assert paid_row["status"] == "paid"
    assert paid_row["paidKind"] == "scheduled"
    assert paid_row["transactionId"] == data["transactionId"]

    # Перевод со счёта-источника по умолчанию (payment_account_id) на сплит-счёт
    transfer = _transactions(client, auth_headers, kind="transfer")["items"][0]
    assert transfer["kind"] == "transfer"
    assert transfer["accountId"] == card["id"]
    assert transfer["toAccountId"] == account["id"]
    assert transfer["categoryId"] is None
    assert transfer["source"] == "split_payment"
    assert transfer["isSystem"] is True
    assert _d(transfer["amount"]) == Decimal("2000.00")

    # Долг уменьшился, доступное выросло; погашение — не расход
    accounts = _accounts_by_id(client, auth_headers)
    assert _d(accounts[account["id"]]["debt"]) == Decimal("6000.00")
    assert _d(accounts[account["id"]]["available"]) == Decimal("4000.00")
    assert _d(accounts[account["id"]]["balance"]) == Decimal("-6000.00")
    assert _d(accounts[card["id"]]["balance"]) == Decimal("98000.00")
    summary = client.get(f"{BASE}/reports/summary", headers=auth_headers).json()
    assert _d(summary["expense"]) == Decimal("8000.00")

    # Повторная оплата той же строки — 400
    response = _pay(client, auth_headers, [first["id"]])
    assert response.status_code == 400


def test_pay_before_due_date_is_early_and_keeps_schedule_dates(client, auth_headers):
    card = _create_card(client, auth_headers)
    account = _create_split_account(client, auth_headers, paymentAccountId=card["id"])
    category = _expense_category(client, auth_headers)
    purchase = _create_purchase(
        client, auth_headers, account["id"], category["id"], amount="8000.00", term_months=4
    )
    dates_before = [p["dueDate"] for p in purchase["payments"]]
    today = _today()
    assert date.fromisoformat(dates_before[0]) > today

    # Платим раньше срока: строка закрыта, даты остальных строк не меняются
    response = _pay(client, auth_headers, [purchase["payments"][0]["id"]], paid_date=today)
    assert response.status_code == 200, response.text
    updated = response.json()["purchase"]
    paid_row = updated["payments"][0]
    assert paid_row["paid"] is True
    assert paid_row["paidKind"] == "early"
    assert paid_row["paidDate"] == today.isoformat()
    assert [p["dueDate"] for p in updated["payments"]] == dates_before
    assert all(p["status"] == "pending" for p in updated["payments"][1:])
    assert _d(updated["payments"][1]["amount"]) == Decimal("2000.00")


def test_pay_without_source_account_requires_explicit_from_account(client, auth_headers):
    account = _create_split_account(client, auth_headers)  # paymentAccountId не задан
    category = _expense_category(client, auth_headers)
    purchase = _create_purchase(
        client, auth_headers, account["id"], category["id"], amount="4000.00", term_months=2
    )

    response = _pay(client, auth_headers, [purchase["payments"][0]["id"]])
    assert response.status_code == 400

    card = _create_card(client, auth_headers)
    response = _pay(
        client, auth_headers, [purchase["payments"][0]["id"]], from_account_id=card["id"]
    )
    assert response.status_code == 200, response.text


def test_pay_all_payments_closes_purchase(client, auth_headers):
    card = _create_card(client, auth_headers)
    account = _create_split_account(
        client, auth_headers, credit_limit="10000.00", paymentAccountId=card["id"]
    )
    category = _expense_category(client, auth_headers)
    purchase = _create_purchase(
        client, auth_headers, account["id"], category["id"], amount="8000.00", term_months=4
    )
    payment_ids = [p["id"] for p in purchase["payments"]]

    response = _pay(client, auth_headers, payment_ids)
    assert response.status_code == 200, response.text
    data = response.json()
    # Один перевод на сумму всех оплаченных строк
    assert _d(data["amount"]) == Decimal("8000.00")
    updated = data["purchase"]
    assert updated["status"] == "closed"
    assert updated["paymentsPaid"] == 4
    assert _d(updated["remainingAmount"]) == Decimal("0.00")
    assert updated["progress"] == 100.0
    assert all(p["status"] == "paid" for p in updated["payments"])

    accounts = _accounts_by_id(client, auth_headers)
    assert _d(accounts[account["id"]]["debt"]) == Decimal("0.00")
    assert _d(accounts[account["id"]]["available"]) == Decimal("10000.00")
    assert accounts[account["id"]]["nearestPaymentDate"] is None

    # Закрытая покупка не принимает платежи
    response = _pay(client, auth_headers, [payment_ids[0]])
    assert response.status_code == 400


# ============================================================
# ФАКТИЧЕСКАЯ СУММА ПЛАТЕЖА (ОТКЛОНЕНИЕ ОТ ГРАФИКА)
# ============================================================


def test_pay_overpayment_reduces_tail(client, auth_headers):
    card = _create_card(client, auth_headers)
    account = _create_split_account(
        client, auth_headers, credit_limit="10000.00", paymentAccountId=card["id"]
    )
    category = _expense_category(client, auth_headers)
    purchase = _create_purchase(
        client, auth_headers, account["id"], category["id"], amount="8000.00", term_months=4
    )
    before = purchase["payments"]
    first = before[0]
    overpay = Decimal("500.00")
    actual = _d(first["amount"]) + overpay

    response = _pay(client, auth_headers, [first["id"]], amount=actual)
    assert response.status_code == 200, response.text
    data = response.json()

    # Отклонение — в ответе, перевод на фактическую сумму
    assert _d(data["deviation"]) == overpay
    assert _d(data["amount"]) == actual
    transfer = _transactions(client, auth_headers, kind="transfer")["items"][0]
    assert _d(transfer["amount"]) == actual

    updated = data["purchase"]
    payments = updated["payments"]
    # Число строк и даты графика не изменились
    assert [p["dueDate"] for p in payments] == [p["dueDate"] for p in before]
    # Оплаченная строка хранит факт, хвост графика уменьшился на переплату
    assert payments[0]["status"] == "paid"
    assert _d(payments[0]["amount"]) == actual
    assert [_d(p["amount"]) for p in payments[1:]] == [
        Decimal("2000.00"),
        Decimal("2000.00"),
        Decimal("2000.00") - overpay,
    ]
    assert _d(updated["paidAmount"]) == actual
    assert _d(updated["remainingAmount"]) == Decimal("8000.00") - actual
    assert updated["paymentsPaid"] == 1
    assert updated["status"] == "active"

    # Долг сплит-счёта уменьшился на фактический платёж
    accounts = _accounts_by_id(client, auth_headers)
    remaining_debt = Decimal("8000.00") - actual
    assert _d(accounts[account["id"]]["debt"]) == remaining_debt
    assert _d(accounts[account["id"]]["available"]) == Decimal("10000.00") - remaining_debt


def test_pay_overpayment_covering_rest_closes_purchase(client, auth_headers):
    card = _create_card(client, auth_headers)
    account = _create_split_account(
        client, auth_headers, credit_limit="10000.00", paymentAccountId=card["id"]
    )
    category = _expense_category(client, auth_headers)
    purchase = _create_purchase(
        client, auth_headers, account["id"], category["id"], amount="8000.00", term_months=4
    )
    first = purchase["payments"][0]

    # Платим первую строку суммой всего остатка по покупке
    response = _pay(client, auth_headers, [first["id"]], amount=Decimal("8000.00"))
    assert response.status_code == 200, response.text
    data = response.json()
    assert _d(data["deviation"]) == Decimal("6000.00")
    updated = data["purchase"]
    assert updated["status"] == "closed"
    assert updated["paymentsPaid"] == 1
    assert updated["paymentsTotal"] == 1
    assert _d(updated["paidAmount"]) == Decimal("8000.00")
    assert _d(updated["remainingAmount"]) == Decimal("0.00")
    assert updated["progress"] == 100.0
    assert _d(_accounts_by_id(client, auth_headers)[account["id"]]["debt"]) == Decimal("0.00")


def test_pay_overpayment_more_than_remaining_is_rejected(client, auth_headers):
    card = _create_card(client, auth_headers)
    account = _create_split_account(client, auth_headers, paymentAccountId=card["id"])
    category = _expense_category(client, auth_headers)
    purchase = _create_purchase(
        client, auth_headers, account["id"], category["id"], amount="8000.00", term_months=4
    )

    response = _pay(client, auth_headers, [purchase["payments"][0]["id"]], amount="8000.01")
    assert response.status_code == 400, response.text

    # Ничего не изменилось: строка не оплачена, график прежний, переводов нет
    after = client.get(f"{BASE}/split/purchases", headers=auth_headers).json()[0]
    assert after["paymentsPaid"] == 0
    assert [_d(p["amount"]) for p in after["payments"]] == [Decimal("2000.00")] * 4
    assert _transactions(client, auth_headers, kind="transfer")["items"] == []


def test_pay_underpayment_increases_tail(client, auth_headers):
    card = _create_card(client, auth_headers)
    account = _create_split_account(client, auth_headers, paymentAccountId=card["id"])
    category = _expense_category(client, auth_headers)
    purchase = _create_purchase(
        client, auth_headers, account["id"], category["id"], amount="8000.00", term_months=4
    )
    first = purchase["payments"][0]
    actual = Decimal("1500.00")

    response = _pay(client, auth_headers, [first["id"]], amount=actual)
    assert response.status_code == 200, response.text
    data = response.json()
    assert _d(data["deviation"]) == Decimal("-500.00")
    assert _d(data["amount"]) == actual

    updated = data["purchase"]
    payments = updated["payments"]
    # Оплаченная строка — факт, последняя pending-строка выросла на недоплату
    assert _d(payments[0]["amount"]) == actual
    assert [_d(p["amount"]) for p in payments[1:]] == [
        Decimal("2000.00"),
        Decimal("2000.00"),
        Decimal("2500.00"),
    ]
    assert _d(updated["paidAmount"]) == actual
    assert _d(updated["remainingAmount"]) == Decimal("8000.00") - actual
    # Сумма строк покупки не изменилась
    total = sum((_d(p["amount"]) for p in payments), Decimal("0.00"))
    assert total == Decimal("8000.00")


def test_pay_underpayment_without_pending_is_rejected(client, auth_headers):
    card = _create_card(client, auth_headers)
    account = _create_split_account(client, auth_headers, paymentAccountId=card["id"])
    category = _expense_category(client, auth_headers)
    purchase = _create_purchase(
        client, auth_headers, account["id"], category["id"], amount="8000.00", term_months=4
    )
    payment_ids = [p["id"] for p in purchase["payments"]]

    # Все строки разом, суммой меньше графика → сдвигать некуда — 400
    response = _pay(client, auth_headers, payment_ids, amount="7000.00")
    assert response.status_code == 400, response.text
    after = client.get(f"{BASE}/split/purchases", headers=auth_headers).json()[0]
    assert after["paymentsPaid"] == 0
    assert _transactions(client, auth_headers, kind="transfer")["items"] == []


def test_pay_without_amount_keeps_plan(client, auth_headers):
    card = _create_card(client, auth_headers)
    account = _create_split_account(client, auth_headers, paymentAccountId=card["id"])
    category = _expense_category(client, auth_headers)
    purchase = _create_purchase(
        client, auth_headers, account["id"], category["id"], amount="8000.00", term_months=4
    )
    first = purchase["payments"][0]

    response = _pay(client, auth_headers, [first["id"]])
    assert response.status_code == 200, response.text
    data = response.json()
    assert _d(data["deviation"]) == Decimal("0.00")
    assert _d(data["amount"]) == Decimal("2000.00")
    updated = data["purchase"]
    assert [_d(p["amount"]) for p in updated["payments"]] == [Decimal("2000.00")] * 4


def test_pay_payments_from_different_purchases_is_rejected(
    client, auth_headers, second_user_headers
):
    card = _create_card(client, auth_headers)
    account = _create_split_account(client, auth_headers, paymentAccountId=card["id"])
    category = _expense_category(client, auth_headers)
    first = _create_purchase(
        client, auth_headers, account["id"], category["id"], amount="4000.00", term_months=2
    )
    second = _create_purchase(
        client, auth_headers, account["id"], category["id"], amount="4000.00", term_months=2
    )

    response = _pay(client, auth_headers, [first["payments"][0]["id"], second["payments"][0]["id"]])
    assert response.status_code == 400

    # Чужой платёж — 404 (платёж принадлежит другому пользователю)
    other_user_response = client.post(
        f"{BASE}/accounts", json={"name": "Чужой", "type": "cash"}, headers=second_user_headers
    )
    assert other_user_response.status_code == 201
    foreign = client.post(
        f"{BASE}/split/payments/pay",
        json={"paymentIds": [first["payments"][0]["id"]], "fromAccountId": card["id"]},
        headers=second_user_headers,
    )
    assert foreign.status_code == 404
