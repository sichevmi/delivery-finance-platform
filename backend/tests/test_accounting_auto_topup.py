"""Тесты авто-пополнения карты (``type='card'``) с накопительного счёта.

Проверяется: поля ``funding_account_id`` / ``funding_enabled`` / ``funding_limit``
(создание, правка, валидации), перевод ``source='auto_topup'`` при нехватке
средств на расход и перевод с карты, лимит за календарный месяц, нехватка
средств на счёте-источнике (400 и ни одной операции), исключение пополнений из
отчётов, а также очистка ссылок при смене типа/удалении счёта-источника.
"""

from decimal import Decimal

from app.modules.accounting.models import Account

BASE = "/api/v1/accounting"


def _d(value) -> Decimal:
    return Decimal(str(value))


def _create_account(client, headers, name="Счёт", **kwargs):
    payload = {"name": name, "type": "cash"}
    payload.update(kwargs)
    response = client.post(f"{BASE}/accounts", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _create_category(client, headers, kind):
    response = client.get(f"{BASE}/categories", params={"kind": kind}, headers=headers)
    assert response.status_code == 200, response.text
    categories = response.json()
    assert categories
    return categories[0]


def _create_transaction(client, headers, account_id, category_id, amount, occurred_at):
    response = client.post(
        f"{BASE}/transactions",
        json={
            "accountId": account_id,
            "categoryId": category_id,
            "amount": str(amount),
            "occurredAt": occurred_at,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_transfer(client, headers, from_id, to_id, amount, occurred_at):
    response = client.post(
        f"{BASE}/transfers",
        json={
            "fromAccountId": from_id,
            "toAccountId": to_id,
            "amount": str(amount),
            "occurredAt": occurred_at,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def _accounts(client, headers):
    response = client.get(f"{BASE}/accounts", headers=headers)
    assert response.status_code == 200, response.text
    return {a["id"]: a for a in response.json()}


def _transactions(client, headers, **params):
    response = client.get(f"{BASE}/transactions", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _card_with_savings(client, headers, card_balance="100.00", savings_balance="1000.00", **kwargs):
    """Карта с включённым авто-пополнением и её счёт-источник."""
    savings = _create_account(
        client, headers, name="Накопления", type="savings", initialBalance=savings_balance
    )
    payload = {"fundingAccountId": savings["id"], "fundingEnabled": True}
    payload.update(kwargs)
    card = _create_account(
        client, headers, name="Карта", type="card", initialBalance=card_balance, **payload
    )
    return card, savings


# ============================================================
# ПОЛЯ И ВАЛИДАЦИИ
# ============================================================


def test_card_funding_fields_roundtrip(client, auth_headers):
    savings = _create_account(
        client, auth_headers, name="Копилка", type="savings", initialBalance="500.00"
    )
    card = _create_account(
        client,
        auth_headers,
        name="Карта",
        type="card",
        fundingAccountId=savings["id"],
        fundingEnabled=True,
        fundingLimit="3000.00",
    )
    assert card["fundingAccountId"] == savings["id"]
    assert card["fundingEnabled"] is True
    assert _d(card["fundingLimit"]) == Decimal("3000.00")

    # По умолчанию авто-пополнение выключено
    plain = _create_account(client, auth_headers, name="Вторая карта", type="card")
    assert plain["fundingAccountId"] is None
    assert plain["fundingEnabled"] is False
    assert plain["fundingLimit"] is None

    response = client.patch(
        f"{BASE}/accounts/{plain['id']}",
        json={"fundingAccountId": savings["id"], "fundingEnabled": True},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["fundingAccountId"] == savings["id"]
    assert response.json()["fundingEnabled"] is True

    response = client.patch(
        f"{BASE}/accounts/{plain['id']}",
        json={"fundingEnabled": False, "fundingAccountId": None},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["fundingAccountId"] is None
    assert response.json()["fundingEnabled"] is False


def test_funding_only_available_for_card(client, auth_headers):
    savings = _create_account(
        client, auth_headers, name="Копилка", type="savings", initialBalance="500.00"
    )
    response = client.post(
        f"{BASE}/accounts",
        json={
            "name": "Наличные",
            "type": "cash",
            "fundingAccountId": savings["id"],
            "fundingEnabled": True,
        },
        headers=auth_headers,
    )
    assert response.status_code == 400
    assert "только для счёта «Карта»" in response.json()["detail"]

    cash = _create_account(client, auth_headers, name="Наличные")
    response = client.patch(
        f"{BASE}/accounts/{cash['id']}",
        json={"fundingAccountId": savings["id"], "fundingEnabled": True},
        headers=auth_headers,
    )
    assert response.status_code == 400
    assert "только для счёта «Карта»" in response.json()["detail"]


def test_funding_source_must_be_savings(client, auth_headers):
    cash = _create_account(client, auth_headers, name="Наличные")
    response = client.post(
        f"{BASE}/accounts",
        json={
            "name": "Карта",
            "type": "card",
            "fundingAccountId": cash["id"],
            "fundingEnabled": True,
        },
        headers=auth_headers,
    )
    assert response.status_code == 400
    assert "накопительным" in response.json()["detail"]


def test_funding_enabled_requires_source(client, auth_headers):
    response = client.post(
        f"{BASE}/accounts",
        json={"name": "Карта", "type": "card", "fundingEnabled": True},
        headers=auth_headers,
    )
    assert response.status_code == 400
    assert "счёт-источник" in response.json()["detail"].lower()


def test_funding_source_archived_rejected(client, auth_headers):
    savings = _create_account(client, auth_headers, name="Копилка", type="savings")
    response = client.patch(
        f"{BASE}/accounts/{savings['id']}",
        json={"isArchived": True},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    response = client.post(
        f"{BASE}/accounts",
        json={
            "name": "Карта",
            "type": "card",
            "fundingAccountId": savings["id"],
            "fundingEnabled": True,
        },
        headers=auth_headers,
    )
    assert response.status_code == 400
    assert "архиве" in response.json()["detail"]


def test_funding_source_of_other_user_not_found(client, auth_headers, second_user_headers):
    foreign = _create_account(client, second_user_headers, name="Чужая копилка", type="savings")
    response = client.post(
        f"{BASE}/accounts",
        json={
            "name": "Карта",
            "type": "card",
            "fundingAccountId": foreign["id"],
            "fundingEnabled": True,
        },
        headers=auth_headers,
    )
    assert response.status_code == 404


def test_funding_limit_must_be_positive(client, auth_headers):
    savings = _create_account(client, auth_headers, name="Копилка", type="savings")
    response = client.post(
        f"{BASE}/accounts",
        json={
            "name": "Карта",
            "type": "card",
            "fundingAccountId": savings["id"],
            "fundingEnabled": True,
            "fundingLimit": "0",
        },
        headers=auth_headers,
    )
    assert response.status_code == 422


def test_funding_cycle_rejected(client, auth_headers, db_session):
    card, savings = _card_with_savings(client, auth_headers)
    # Искусственный цикл: у счёта-источника вручную проставлен источник = карта
    db_session.query(Account).filter(Account.id == savings["id"]).update(
        {Account.funding_account_id: card["id"]}, synchronize_session=False
    )
    db_session.commit()
    response = client.patch(
        f"{BASE}/accounts/{card['id']}",
        json={"fundingAccountId": savings["id"], "fundingEnabled": True},
        headers=auth_headers,
    )
    assert response.status_code == 400
    assert "цикл" in response.json()["detail"].lower()


# ============================================================
# АВТО-ПОПОЛНЕНИЕ ПРИ РАСХОДЕ
# ============================================================


def test_expense_with_sufficient_balance_no_topup(client, auth_headers):
    card, savings = _card_with_savings(client, auth_headers)
    expense = _create_category(client, auth_headers, "expense")

    _create_transaction(
        client, auth_headers, card["id"], expense["id"], "50.00", "2026-01-10T10:00:00"
    )

    accounts = _accounts(client, auth_headers)
    assert _d(accounts[card["id"]]["balance"]) == Decimal("50.00")
    assert _d(accounts[savings["id"]]["balance"]) == Decimal("1000.00")
    assert _transactions(client, auth_headers, source="auto_topup")["total"] == 0


def test_expense_triggers_auto_topup_transfer(client, auth_headers):
    card, savings = _card_with_savings(client, auth_headers)
    expense = _create_category(client, auth_headers, "expense")

    _create_transaction(
        client, auth_headers, card["id"], expense["id"], "300.00", "2026-01-10T10:00:00"
    )

    accounts = _accounts(client, auth_headers)
    # Карта ушла в ноль, недостающее (100 - 300 → 200) пришло с накопительного
    assert _d(accounts[card["id"]]["balance"]) == Decimal("0.00")
    assert _d(accounts[savings["id"]]["balance"]) == Decimal("800.00")

    topup = _transactions(client, auth_headers, source="auto_topup")
    assert topup["total"] == 1
    item = topup["items"][0]
    assert item["kind"] == "transfer"
    assert item["isSystem"] is True
    assert _d(item["amount"]) == Decimal("200.00")
    assert item["accountId"] == savings["id"]
    assert item["toAccountId"] == card["id"]
    assert item["comment"] == "Авто-пополнение с «Накопления»"
    assert item["transferGroupId"]


def test_auto_topup_disabled_allows_negative_balance(client, auth_headers):
    savings = _create_account(
        client, auth_headers, name="Накопления", type="savings", initialBalance="1000.00"
    )
    card = _create_account(
        client,
        auth_headers,
        name="Карта",
        type="card",
        initialBalance="100.00",
        fundingAccountId=savings["id"],
        fundingEnabled=False,
    )
    expense = _create_category(client, auth_headers, "expense")

    _create_transaction(
        client, auth_headers, card["id"], expense["id"], "300.00", "2026-01-10T10:00:00"
    )

    accounts = _accounts(client, auth_headers)
    assert _d(accounts[card["id"]]["balance"]) == Decimal("-200.00")
    assert _d(accounts[savings["id"]]["balance"]) == Decimal("1000.00")
    assert _transactions(client, auth_headers, source="auto_topup")["total"] == 0


def test_auto_topup_insufficient_source_returns_400_without_operations(client, auth_headers):
    card, savings = _card_with_savings(client, auth_headers, savings_balance="50.00")
    expense = _create_category(client, auth_headers, "expense")

    response = client.post(
        f"{BASE}/transactions",
        json={
            "accountId": card["id"],
            "categoryId": expense["id"],
            "amount": "300.00",
            "occurredAt": "2026-01-10T10:00:00",
        },
        headers=auth_headers,
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Недостаточно средств на карте и на счёте-источнике"

    # Ни операции, ни пополнения не создано, балансы не изменились
    assert _transactions(client, auth_headers)["total"] == 0
    accounts = _accounts(client, auth_headers)
    assert _d(accounts[card["id"]]["balance"]) == Decimal("100.00")
    assert _d(accounts[savings["id"]]["balance"]) == Decimal("50.00")


def test_auto_topup_respects_monthly_limit(client, auth_headers):
    card, savings = _card_with_savings(client, auth_headers, fundingLimit="500.00")
    expense = _create_category(client, auth_headers, "expense")

    # Не хватает 300 из лимита 500 — пополнение проходит
    _create_transaction(
        client, auth_headers, card["id"], expense["id"], "400.00", "2026-01-10T10:00:00"
    )
    # Ещё 400 при остатке лимита 200 — отказ
    response = client.post(
        f"{BASE}/transactions",
        json={
            "accountId": card["id"],
            "categoryId": expense["id"],
            "amount": "400.00",
            "occurredAt": "2026-01-11T10:00:00",
        },
        headers=auth_headers,
    )
    assert response.status_code == 400
    assert "лимит авто-пополнения" in response.json()["detail"].lower()
    # В следующем месяце счётчик лимита обнуляется
    _create_transaction(
        client, auth_headers, card["id"], expense["id"], "400.00", "2026-02-01T10:00:00"
    )

    accounts = _accounts(client, auth_headers)
    assert _d(accounts[card["id"]]["balance"]) == Decimal("0.00")
    # Пополнения: 300 (январь) + 400 (февраль, новый лимит) = 700
    assert _d(accounts[savings["id"]]["balance"]) == Decimal("300.00")
    assert _transactions(client, auth_headers, source="auto_topup")["total"] == 2


def test_transfer_from_card_triggers_auto_topup(client, auth_headers):
    card, savings = _card_with_savings(client, auth_headers)
    cash = _create_account(client, auth_headers, name="Наличные")

    tx = _create_transfer(
        client, auth_headers, card["id"], cash["id"], "300.00", "2026-01-10T12:00:00"
    )
    assert tx["source"] == "manual"

    accounts = _accounts(client, auth_headers)
    assert _d(accounts[card["id"]]["balance"]) == Decimal("0.00")
    assert _d(accounts[cash["id"]]["balance"]) == Decimal("300.00")
    assert _d(accounts[savings["id"]]["balance"]) == Decimal("800.00")
    assert _transactions(client, auth_headers, source="auto_topup")["total"] == 1


# ============================================================
# ОТЧЁТЫ И СУММЫ
# ============================================================


def test_auto_topup_excluded_from_reports(client, auth_headers):
    card, savings = _card_with_savings(client, auth_headers)
    expense = _create_category(client, auth_headers, "expense")

    _create_transaction(
        client, auth_headers, card["id"], expense["id"], "300.00", "2026-01-10T10:00:00"
    )

    summary = client.get(f"{BASE}/reports/summary", headers=auth_headers).json()
    assert _d(summary["income"]) == Decimal("0.00")
    assert _d(summary["expense"]) == Decimal("300.00")
    assert _d(summary["balance"]) == Decimal("-300.00")
    assert summary["transactionsCount"] == 1

    by_category = client.get(
        f"{BASE}/reports/by-category", params={"kind": "expense"}, headers=auth_headers
    ).json()
    assert _d(by_category["total"]) == Decimal("300.00")
    assert len(by_category["items"]) == 1

    monthly = client.get(
        f"{BASE}/reports/monthly", params={"year": 2026}, headers=auth_headers
    ).json()
    january = monthly["months"][0]
    assert _d(january["income"]) == Decimal("0.00")
    assert _d(january["expense"]) == Decimal("300.00")

    # В списке операций пополнение остаётся переводом (в доходы/расходы не идёт)
    data = _transactions(client, auth_headers)
    assert data["total"] == 2
    assert _d(data["sumIncome"]) == Decimal("0.00")
    assert _d(data["sumExpense"]) == Decimal("300.00")


# ============================================================
# ОЧИСТКА ССЫЛОК
# ============================================================


def test_savings_type_change_clears_funding_refs(client, auth_headers):
    card, savings = _card_with_savings(client, auth_headers)
    response = client.patch(
        f"{BASE}/accounts/{savings['id']}",
        json={"type": "cash"},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text

    accounts = _accounts(client, auth_headers)
    assert accounts[card["id"]]["fundingAccountId"] is None
    assert accounts[card["id"]]["fundingEnabled"] is False


def test_delete_savings_clears_funding_refs(client, auth_headers):
    card, savings = _card_with_savings(client, auth_headers)
    response = client.delete(f"{BASE}/accounts/{savings['id']}", headers=auth_headers)
    assert response.status_code in (200, 204), response.text

    accounts = _accounts(client, auth_headers)
    assert accounts[card["id"]]["fundingAccountId"] is None
    assert accounts[card["id"]]["fundingEnabled"] is False
