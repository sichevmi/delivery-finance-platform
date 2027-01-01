"""Тесты переводов между счетами (``kind='transfer'``).

Проверяется: балансы (from −, to +), исключение переводов из отчётов, фильтр
операций по счёту с обеих сторон, валидации, правка/удаление, а также учёт
переводов в базе начисления процентов по накопительному счёту.
"""

from datetime import date, datetime
from decimal import Decimal

from app.modules.accounting import interest
from app.modules.accounting.models import Account, Transaction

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


def _create_transfer(client, headers, from_id, to_id, amount, occurred_at, comment=None):
    payload = {
        "fromAccountId": from_id,
        "toAccountId": to_id,
        "amount": str(amount),
        "occurredAt": occurred_at,
    }
    if comment is not None:
        payload["comment"] = comment
    response = client.post(f"{BASE}/transfers", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _accounts(client, headers):
    response = client.get(f"{BASE}/accounts", headers=headers)
    assert response.status_code == 200, response.text
    return {a["id"]: a for a in response.json()}


# ============================================================
# БАЛАНСЫ
# ============================================================


def test_create_transfer_moves_money_and_returns_transaction(client, auth_headers):
    card = _create_account(
        client, auth_headers, name="Карта", type="card", initialBalance="1000.00"
    )
    cash = _create_account(client, auth_headers, name="Наличные")

    tx = _create_transfer(
        client,
        auth_headers,
        card["id"],
        cash["id"],
        "300.50",
        "2026-01-10T12:00:00",
        comment="Снятие",
    )

    assert tx["kind"] == "transfer"
    assert tx["categoryId"] is None
    assert tx["accountId"] == card["id"]  # счёт-источник
    assert tx["toAccountId"] == cash["id"]  # счёт-получатель
    assert tx["transferGroupId"]  # UUID бизнес-операции
    assert _d(tx["amount"]) == Decimal("300.50")
    assert tx["source"] == "manual"
    assert tx["comment"] == "Снятие"

    accounts = _accounts(client, auth_headers)
    assert _d(accounts[card["id"]]["balance"]) == Decimal("699.50")
    assert _d(accounts[cash["id"]]["balance"]) == Decimal("300.50")
    # Общая сумма по счетам не изменилась
    total = sum(_d(a["balance"]) for a in accounts.values())
    assert total == Decimal("1000.00")


def test_transfer_does_not_change_total_balance(client, auth_headers):
    first = _create_account(
        client, auth_headers, name="Карта", type="card", initialBalance="500.00"
    )
    second = _create_account(client, auth_headers, name="Сейв", type="savings", interestRate="13")

    _create_transfer(
        client, auth_headers, first["id"], second["id"], "200.00", "2026-01-10T12:00:00"
    )

    accounts = _accounts(client, auth_headers)
    assert _d(accounts[first["id"]]["balance"]) == Decimal("300.00")
    assert _d(accounts[second["id"]]["balance"]) == Decimal("200.00")
    assert sum(_d(a["balance"]) for a in accounts.values()) == Decimal("500.00")


# ============================================================
# ОТЧЁТЫ
# ============================================================


def test_transfer_is_excluded_from_all_reports(client, auth_headers):
    card = _create_account(
        client, auth_headers, name="Карта", type="card", initialBalance="1000.00"
    )
    cash = _create_account(client, auth_headers, name="Наличные")
    expense_category = _create_category(client, auth_headers, "expense")
    income_category = _create_category(client, auth_headers, "income")

    _create_transaction(
        client, auth_headers, card["id"], expense_category["id"], "100.00", "2026-01-10T10:00:00"
    )
    _create_transaction(
        client, auth_headers, cash["id"], income_category["id"], "500.00", "2026-01-10T11:00:00"
    )
    _create_transfer(client, auth_headers, card["id"], cash["id"], "300.00", "2026-01-10T12:00:00")

    summary = client.get(f"{BASE}/reports/summary", headers=auth_headers).json()
    assert _d(summary["income"]) == Decimal("500.00")
    assert _d(summary["expense"]) == Decimal("100.00")
    assert _d(summary["balance"]) == Decimal("400.00")
    assert summary["transactionsCount"] == 2

    by_category = client.get(
        f"{BASE}/reports/by-category", params={"kind": "expense"}, headers=auth_headers
    ).json()
    assert _d(by_category["total"]) == Decimal("100.00")
    assert len(by_category["items"]) == 1

    monthly = client.get(
        f"{BASE}/reports/monthly", params={"year": 2026}, headers=auth_headers
    ).json()
    january = monthly["months"][0]
    assert _d(january["income"]) == Decimal("500.00")
    assert _d(january["expense"]) == Decimal("100.00")
    assert sum(_d(m["expense"]) for m in monthly["months"]) == Decimal("100.00")
    assert sum(_d(m["income"]) for m in monthly["months"]) == Decimal("500.00")

    daily = client.get(
        f"{BASE}/reports/daily", params={"kind": "expense"}, headers=auth_headers
    ).json()
    assert _d(daily["total"]) == Decimal("100.00")
    assert len(daily["items"]) == 1


# ============================================================
# СПИСОК ОПЕРАЦИЙ
# ============================================================


def test_account_filter_matches_both_sides_of_transfer(client, auth_headers):
    card = _create_account(client, auth_headers, name="Карта", type="card")
    cash = _create_account(client, auth_headers, name="Наличные")
    other = _create_account(client, auth_headers, name="Другое")

    _create_transfer(client, auth_headers, card["id"], cash["id"], "300.00", "2026-01-10T12:00:00")

    from_list = client.get(
        f"{BASE}/transactions", params={"accountId": card["id"]}, headers=auth_headers
    ).json()
    assert from_list["total"] == 1
    assert from_list["items"][0]["kind"] == "transfer"

    to_list = client.get(
        f"{BASE}/transactions", params={"accountId": cash["id"]}, headers=auth_headers
    ).json()
    assert to_list["total"] == 1
    assert to_list["items"][0]["id"] == from_list["items"][0]["id"]

    other_list = client.get(
        f"{BASE}/transactions", params={"accountId": other["id"]}, headers=auth_headers
    ).json()
    assert other_list["total"] == 0


def test_kind_filter_and_sum_transfer(client, auth_headers):
    card = _create_account(
        client, auth_headers, name="Карта", type="card", initialBalance="5000.00"
    )
    cash = _create_account(client, auth_headers, name="Наличные")
    expense_category = _create_category(client, auth_headers, "expense")

    _create_transaction(
        client, auth_headers, card["id"], expense_category["id"], "10.00", "2026-01-10T09:00:00"
    )
    _create_transfer(client, auth_headers, card["id"], cash["id"], "100.00", "2026-01-10T10:00:00")
    _create_transfer(client, auth_headers, card["id"], cash["id"], "50.00", "2026-01-10T11:00:00")

    only_transfers = client.get(
        f"{BASE}/transactions", params={"kind": "transfer"}, headers=auth_headers
    ).json()
    assert only_transfers["total"] == 2
    assert _d(only_transfers["sumTransfer"]) == Decimal("150.00")
    assert _d(only_transfers["sumExpense"]) == Decimal("0")
    assert _d(only_transfers["sumIncome"]) == Decimal("0")
    assert all(item["kind"] == "transfer" for item in only_transfers["items"])

    everything = client.get(f"{BASE}/transactions", headers=auth_headers).json()
    assert everything["total"] == 3
    assert _d(everything["sumTransfer"]) == Decimal("150.00")
    assert _d(everything["sumExpense"]) == Decimal("10.00")

    only_expenses = client.get(
        f"{BASE}/transactions", params={"kind": "expense"}, headers=auth_headers
    ).json()
    assert only_expenses["total"] == 1
    assert _d(only_expenses["sumExpense"]) == Decimal("10.00")
    assert _d(only_expenses["sumTransfer"]) == Decimal("0")


# ============================================================
# ВАЛИДАЦИИ
# ============================================================


def test_transfer_validation_errors(client, auth_headers, second_user_headers):
    card = _create_account(
        client, auth_headers, name="Карта", type="card", initialBalance="1000.00"
    )
    cash = _create_account(client, auth_headers, name="Наличные")

    # Тот же счёт-источник и получатель
    response = client.post(
        f"{BASE}/transfers",
        json={
            "fromAccountId": card["id"],
            "toAccountId": card["id"],
            "amount": "10.00",
            "occurredAt": "2026-01-10T12:00:00",
        },
        headers=auth_headers,
    )
    assert response.status_code == 400

    # Несуществующий счёт
    response = client.post(
        f"{BASE}/transfers",
        json={
            "fromAccountId": card["id"],
            "toAccountId": 99999,
            "amount": "10.00",
            "occurredAt": "2026-01-10T12:00:00",
        },
        headers=auth_headers,
    )
    assert response.status_code == 404

    # Нулевая сумма
    response = client.post(
        f"{BASE}/transfers",
        json={
            "fromAccountId": card["id"],
            "toAccountId": cash["id"],
            "amount": "0",
            "occurredAt": "2026-01-10T12:00:00",
        },
        headers=auth_headers,
    )
    assert response.status_code == 422

    # Архивный счёт-источник
    archived = _create_account(client, auth_headers, name="Старый")
    client.patch(
        f"{BASE}/accounts/{archived['id']}", json={"isArchived": True}, headers=auth_headers
    )
    response = client.post(
        f"{BASE}/transfers",
        json={
            "fromAccountId": archived["id"],
            "toAccountId": cash["id"],
            "amount": "10.00",
            "occurredAt": "2026-01-10T12:00:00",
        },
        headers=auth_headers,
    )
    assert response.status_code == 400

    # Чужой счёт (второй пользователь)
    foreign = _create_account(client, second_user_headers, name="Чужой")
    response = client.post(
        f"{BASE}/transfers",
        json={
            "fromAccountId": card["id"],
            "toAccountId": foreign["id"],
            "amount": "10.00",
            "occurredAt": "2026-01-10T12:00:00",
        },
        headers=auth_headers,
    )
    assert response.status_code == 404


# ============================================================
# ПРАВКА И УДАЛЕНИЕ
# ============================================================


def test_update_transfer_amount_and_accounts(client, auth_headers):
    card = _create_account(
        client, auth_headers, name="Карта", type="card", initialBalance="1000.00"
    )
    cash = _create_account(client, auth_headers, name="Наличные")
    other = _create_account(client, auth_headers, name="Другое")
    expense_category = _create_category(client, auth_headers, "expense")

    tx = _create_transfer(
        client, auth_headers, card["id"], cash["id"], "300.00", "2026-01-10T12:00:00"
    )

    response = client.patch(
        f"{BASE}/transactions/{tx['id']}",
        json={"amount": "200.00", "toAccountId": other["id"], "comment": "Правка"},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    updated = response.json()
    assert _d(updated["amount"]) == Decimal("200.00")
    assert updated["toAccountId"] == other["id"]
    assert updated["kind"] == "transfer"
    assert updated["comment"] == "Правка"

    accounts = _accounts(client, auth_headers)
    assert _d(accounts[card["id"]]["balance"]) == Decimal("800.00")
    assert _d(accounts[cash["id"]]["balance"]) == Decimal("0.00")
    assert _d(accounts[other["id"]]["balance"]) == Decimal("200.00")

    # Категорию переводу задать нельзя
    response = client.patch(
        f"{BASE}/transactions/{tx['id']}",
        json={"categoryId": expense_category["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 400

    # Источник и получатель не могут совпадать
    response = client.patch(
        f"{BASE}/transactions/{tx['id']}",
        json={"toAccountId": card["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 400


def test_delete_transfer_restores_balances(client, auth_headers):
    card = _create_account(
        client, auth_headers, name="Карта", type="card", initialBalance="1000.00"
    )
    cash = _create_account(client, auth_headers, name="Наличные")

    tx = _create_transfer(
        client, auth_headers, card["id"], cash["id"], "300.00", "2026-01-10T12:00:00"
    )

    response = client.delete(f"{BASE}/transactions/{tx['id']}", headers=auth_headers)
    assert response.status_code == 204

    accounts = _accounts(client, auth_headers)
    assert _d(accounts[card["id"]]["balance"]) == Decimal("1000.00")
    assert _d(accounts[cash["id"]]["balance"]) == Decimal("0.00")


def test_non_transfer_cannot_get_to_account(client, auth_headers):
    card = _create_account(
        client, auth_headers, name="Карта", type="card", initialBalance="1000.00"
    )
    cash = _create_account(client, auth_headers, name="Наличные")
    expense_category = _create_category(client, auth_headers, "expense")
    tx = _create_transaction(
        client, auth_headers, card["id"], expense_category["id"], "100.00", "2026-01-10T10:00:00"
    )

    response = client.patch(
        f"{BASE}/transactions/{tx['id']}", json={"toAccountId": cash["id"]}, headers=auth_headers
    )
    assert response.status_code == 400


def test_delete_account_with_incoming_transfer_is_blocked(client, auth_headers):
    card = _create_account(
        client, auth_headers, name="Карта", type="card", initialBalance="1000.00"
    )
    cash = _create_account(client, auth_headers, name="Наличные")
    _create_transfer(client, auth_headers, card["id"], cash["id"], "300.00", "2026-01-10T12:00:00")

    response = client.delete(f"{BASE}/accounts/{cash['id']}", headers=auth_headers)
    assert response.status_code == 400


# ============================================================
# РЕГРЕСС: НАЧИСЛЕНИЕ ПРОЦЕНТОВ «СЕЙВ»
# ============================================================


def test_transfer_to_savings_counts_in_balance_at(db_session, auth_user):
    card = Account(
        user_id=auth_user.id,
        name="Карта",
        type="card",
        currency="RUB",
        initial_balance=Decimal("0.00"),
    )
    savings = Account(
        user_id=auth_user.id,
        name="Сейв",
        type="savings",
        currency="RUB",
        initial_balance=Decimal("36500.00"),
        interest_rate=Decimal("13"),
    )
    db_session.add_all([card, savings])
    db_session.commit()
    db_session.refresh(card)
    db_session.refresh(savings)

    # Перевод на «Сейв» (2026-01-25 12:00) — на конец дня 25-го учитывается
    db_session.add(
        Transaction(
            user_id=auth_user.id,
            account_id=card.id,
            to_account_id=savings.id,
            category_id=None,
            kind="transfer",
            amount=Decimal("36500.00"),
            occurred_at=datetime(2026, 1, 25, 12, 0, 0),
            source="manual",
            is_system=False,
        )
    )
    db_session.commit()

    # 36500 + 36500 = 73000 → 73000 * 13% / 365 = 26.00
    assert interest.balance_at(db_session, savings, datetime(2026, 1, 26, 0, 0)) == Decimal(
        "73000.00"
    )
    result = interest.accrue_daily_interest(db_session, date(2026, 1, 25))
    assert result["accrued"] == 1
    accrued = db_session.query(Transaction).filter(Transaction.source == "interest").one()
    assert _d(accrued.amount) == Decimal("26.00")


def test_transfer_from_savings_decreases_balance_at(db_session, auth_user):
    savings = Account(
        user_id=auth_user.id,
        name="Сейв",
        type="savings",
        currency="RUB",
        initial_balance=Decimal("36500.00"),
        interest_rate=Decimal("13"),
    )
    card = Account(
        user_id=auth_user.id,
        name="Карта",
        type="card",
        currency="RUB",
        initial_balance=Decimal("0.00"),
    )
    db_session.add_all([savings, card])
    db_session.commit()
    db_session.refresh(savings)
    db_session.refresh(card)

    db_session.add(
        Transaction(
            user_id=auth_user.id,
            account_id=savings.id,
            to_account_id=card.id,
            category_id=None,
            kind="transfer",
            amount=Decimal("10000.00"),
            occurred_at=datetime(2026, 1, 25, 12, 0, 0),
            source="manual",
            is_system=False,
        )
    )
    db_session.commit()

    assert interest.balance_at(db_session, savings, datetime(2026, 1, 26, 0, 0)) == Decimal(
        "26500.00"
    )


# ============================================================
# КАТЕГОРИЯ: ПЕРЕВОД — БЕЗ НЕЁ, ДОХОД/РАСХОД — ТОЛЬКО С НЕЙ
# ============================================================


def test_transfer_is_created_without_category(client, auth_headers):
    """Перевод создаётся без категории: у ``kind='transfer'`` category_id всегда NULL."""
    card = _create_account(client, auth_headers, name="Карта", type="card", initialBalance="500.00")
    cash = _create_account(client, auth_headers, name="Наличные")

    tx = _create_transfer(
        client, auth_headers, card["id"], cash["id"], "100.00", "2026-01-10T12:00:00"
    )

    assert tx["kind"] == "transfer"
    assert tx["categoryId"] is None
    assert tx["accountId"] == card["id"]
    assert tx["toAccountId"] == cash["id"]


def test_transfer_ignores_client_category_id(client, auth_headers):
    """Даже если клиент прислал categoryId, перевод сохраняется с category_id NULL."""
    card = _create_account(client, auth_headers, name="Карта", type="card", initialBalance="500.00")
    cash = _create_account(client, auth_headers, name="Наличные")
    category = _create_category(client, auth_headers, "expense")

    response = client.post(
        f"{BASE}/transfers",
        json={
            "fromAccountId": card["id"],
            "toAccountId": cash["id"],
            "categoryId": category["id"],
            "amount": "100.00",
            "occurredAt": "2026-01-10T12:00:00",
        },
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text
    tx = response.json()
    assert tx["kind"] == "transfer"
    assert tx["categoryId"] is None


def test_income_and_expense_require_category(client, auth_headers):
    """Доход/расход без категории не создаётся (422): категория обязательна."""
    account = _create_account(
        client, auth_headers, name="Карта", type="card", initialBalance="500.00"
    )

    # categoryId не передан вовсе
    response = client.post(
        f"{BASE}/transactions",
        json={
            "accountId": account["id"],
            "amount": "100.00",
            "occurredAt": "2026-01-10T12:00:00",
        },
        headers=auth_headers,
    )
    assert response.status_code == 422, response.text

    # categoryId: null — тоже не проходит
    response = client.post(
        f"{BASE}/transactions",
        json={
            "accountId": account["id"],
            "categoryId": None,
            "amount": "100.00",
            "occurredAt": "2026-01-10T12:00:00",
        },
        headers=auth_headers,
    )
    assert response.status_code == 422, response.text
