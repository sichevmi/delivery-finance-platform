"""Тесты подсистемы «Домашняя бухгалтерия» (модуль accounting)."""

from decimal import Decimal

BASE = "/api/v1/accounting"


def _d(value) -> Decimal:
    """Decimal из JSON-значения (Pydantic может отдавать Decimal строкой)."""
    return Decimal(str(value))


def _create_account(client, headers, name="Наличные", **kwargs):
    payload = {"name": name, "type": "cash"}
    payload.update(kwargs)
    response = client.post(f"{BASE}/accounts", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _get_categories(client, headers, kind=None):
    params = {"kind": kind} if kind else None
    response = client.get(f"{BASE}/categories", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _first_category(client, headers, kind):
    categories = _get_categories(client, headers, kind=kind)
    assert categories, f"Нет категорий вида {kind}"
    return categories[0]


def _create_transaction(
    client, headers, account_id, category_id, amount, occurred_at, comment=None
):
    payload = {
        "accountId": account_id,
        "categoryId": category_id,
        "amount": str(amount),
        "occurredAt": occurred_at,
    }
    if comment is not None:
        payload["comment"] = comment
    response = client.post(f"{BASE}/transactions", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


# ============================================================
# ДОСТУП / АВТОРИЗАЦИЯ
# ============================================================


def test_accounting_requires_auth(client):
    assert client.get(f"{BASE}/accounts").status_code in (401, 403)
    assert client.get(f"{BASE}/categories").status_code in (401, 403)
    assert client.get(f"{BASE}/transactions").status_code in (401, 403)
    assert client.get(f"{BASE}/reports/summary").status_code in (401, 403)
    assert client.get(f"{BASE}/reports/daily").status_code in (401, 403)


# ============================================================
# ДЕФОЛТНЫЕ КАТЕГОРИИ
# ============================================================


def test_default_categories_created_lazily(client, auth_headers):
    categories = _get_categories(client, auth_headers)
    income = [c for c in categories if c["kind"] == "income"]
    expense = [c for c in categories if c["kind"] == "expense"]
    # 4 базовых дохода + системная «Проценты по вкладу»
    assert len(income) == 5
    assert len(expense) == 6
    assert all(c["isArchived"] is False for c in categories)
    assert {"Зарплата", "Продукты"} <= {c["name"] for c in categories}

    # Системная категория для начислений процентов
    interest = [c for c in categories if c["isSystem"]]
    assert len(interest) == 1
    assert interest[0]["name"] == "Проценты по вкладу"
    assert interest[0]["kind"] == "income"
    assert interest[0]["icon"] == "percent"
    assert interest[0]["color"] == "#22c55e"
    assert all(c["isSystem"] is False for c in categories if c is not interest[0])

    # Иконки — ключи lucide (kebab-case, не эмодзи), цвет из палитры задан
    for category in categories:
        assert category["icon"] is not None
        assert category["icon"].isascii(), category["icon"]
        assert "-" in category["icon"] or category["icon"].isalpha(), category["icon"]
        assert category["color"] is not None and category["color"].startswith("#")
    by_name = {c["name"]: c for c in categories}
    assert by_name["Продукты"]["icon"] == "shopping-cart"
    assert by_name["Продукты"]["color"] == "#f97316"
    assert by_name["Зарплата"]["icon"] == "briefcase"

    # Повторный вызов не дублирует категории
    assert len(_get_categories(client, auth_headers)) == len(categories)


def test_default_categories_are_per_user(client, auth_headers, second_user_headers):
    first = _get_categories(client, auth_headers)
    second = _get_categories(client, second_user_headers)
    assert {c["id"] for c in first}.isdisjoint(c["id"] for c in second)


def test_categories_filter_by_kind(client, auth_headers):
    income = _get_categories(client, auth_headers, kind="income")
    assert income and all(c["kind"] == "income" for c in income)


# ============================================================
# СЧЕТА: CRUD
# ============================================================


def test_create_and_list_accounts(client, auth_headers):
    created = _create_account(
        client, auth_headers, name="Карта", type="card", initialBalance="1000.50"
    )
    assert created["name"] == "Карта"
    assert created["type"] == "card"
    assert created["currency"] == "RUB"
    assert _d(created["initialBalance"]) == Decimal("1000.50")
    assert _d(created["balance"]) == Decimal("1000.50")
    assert created["isArchived"] is False

    response = client.get(f"{BASE}/accounts", headers=auth_headers)
    assert response.status_code == 200
    accounts = response.json()
    assert len(accounts) == 1
    assert accounts[0]["id"] == created["id"]


def test_update_account_rename_and_archive(client, auth_headers):
    account = _create_account(client, auth_headers, name="Кошелёк")
    response = client.patch(
        f"{BASE}/accounts/{account['id']}",
        json={"name": "Кошелёк 2", "isArchived": True},
        headers=auth_headers,
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["name"] == "Кошелёк 2"
    assert updated["isArchived"] is True

    # По умолчанию архивные скрыты
    assert client.get(f"{BASE}/accounts", headers=auth_headers).json() == []
    with_archived = client.get(
        f"{BASE}/accounts", params={"includeArchived": "true"}, headers=auth_headers
    ).json()
    assert [a["id"] for a in with_archived] == [account["id"]]


def test_delete_account_without_transactions(client, auth_headers):
    account = _create_account(client, auth_headers)
    response = client.delete(f"{BASE}/accounts/{account['id']}", headers=auth_headers)
    assert response.status_code == 204
    assert client.get(f"{BASE}/accounts", headers=auth_headers).json() == []


def test_delete_account_with_transactions_returns_400(client, auth_headers):
    account = _create_account(client, auth_headers)
    category = _first_category(client, auth_headers, "expense")
    _create_transaction(
        client, auth_headers, account["id"], category["id"], 100, "2026-01-10T12:00:00"
    )

    response = client.delete(f"{BASE}/accounts/{account['id']}", headers=auth_headers)
    assert response.status_code == 400
    assert client.get(f"{BASE}/accounts", headers=auth_headers).json()


def test_account_balance_includes_transactions(client, auth_headers):
    account = _create_account(client, auth_headers, initialBalance="100.00")
    income_category = _first_category(client, auth_headers, "income")
    expense_category = _first_category(client, auth_headers, "expense")

    _create_transaction(
        client, auth_headers, account["id"], income_category["id"], "50.25", "2026-01-10T10:00:00"
    )
    _create_transaction(
        client, auth_headers, account["id"], expense_category["id"], "30.10", "2026-01-11T10:00:00"
    )

    accounts = client.get(f"{BASE}/accounts", headers=auth_headers).json()
    assert _d(accounts[0]["balance"]) == Decimal("120.15")


def test_account_validation_errors(client, auth_headers):
    response = client.post(
        f"{BASE}/accounts", json={"name": "", "type": "cash"}, headers=auth_headers
    )
    assert response.status_code == 422
    response = client.post(
        f"{BASE}/accounts", json={"name": "Счёт", "type": "crypto"}, headers=auth_headers
    )
    assert response.status_code == 422


# ============================================================
# КАТЕГОРИИ: CRUD
# ============================================================


def test_create_update_archive_category(client, auth_headers):
    response = client.post(
        f"{BASE}/categories",
        json={"name": "Такси", "kind": "expense", "icon": "🚕"},
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text
    category = response.json()
    assert category["name"] == "Такси"
    assert category["kind"] == "expense"
    assert category["icon"] == "🚕"
    assert category["parentId"] is None

    response = client.patch(
        f"{BASE}/categories/{category['id']}",
        json={"name": "Такси и каршеринг", "color": "#ff0000"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["name"] == "Такси и каршеринг"
    assert updated["color"] == "#ff0000"

    # Архив скрывает категорию из списка по умолчанию
    client.patch(
        f"{BASE}/categories/{category['id']}", json={"isArchived": True}, headers=auth_headers
    )
    listed_ids = {c["id"] for c in _get_categories(client, auth_headers)}
    assert category["id"] not in listed_ids

    response = client.delete(f"{BASE}/categories/{category['id']}", headers=auth_headers)
    assert response.status_code == 204


def test_category_parent_must_match_kind(client, auth_headers):
    income = _first_category(client, auth_headers, "income")
    response = client.post(
        f"{BASE}/categories",
        json={"name": "Подкатегория", "kind": "expense", "parentId": income["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 400

    # Подкатегория того же типа — ок
    expense = _first_category(client, auth_headers, "expense")
    response = client.post(
        f"{BASE}/categories",
        json={"name": "Продукты в кафе", "kind": "expense", "parentId": expense["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 201
    assert response.json()["parentId"] == expense["id"]


def test_delete_category_with_transactions_returns_400(client, auth_headers):
    account = _create_account(client, auth_headers)
    category = _first_category(client, auth_headers, "expense")
    _create_transaction(
        client, auth_headers, account["id"], category["id"], 10, "2026-01-10T12:00:00"
    )
    response = client.delete(f"{BASE}/categories/{category['id']}", headers=auth_headers)
    assert response.status_code == 400


def test_delete_category_with_children_returns_400(client, auth_headers):
    parent = _first_category(client, auth_headers, "expense")
    response = client.post(
        f"{BASE}/categories",
        json={"name": "Дети", "kind": "expense", "parentId": parent["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 201

    response = client.delete(f"{BASE}/categories/{parent['id']}", headers=auth_headers)
    assert response.status_code == 400


# ============================================================
# ОПЕРАЦИИ
# ============================================================


def test_create_transaction_kind_comes_from_category(client, auth_headers):
    account = _create_account(client, auth_headers)
    income_category = _first_category(client, auth_headers, "income")
    expense_category = _first_category(client, auth_headers, "expense")

    income = _create_transaction(
        client, auth_headers, account["id"], income_category["id"], "1500.00", "2026-01-10T09:30:00"
    )
    assert income["kind"] == "income"
    assert _d(income["amount"]) == Decimal("1500.00")
    assert income["occurredAt"].startswith("2026-01-10T09:30:00")
    assert income["accountId"] == account["id"]
    assert income["categoryId"] == income_category["id"]

    expense = _create_transaction(
        client, auth_headers, account["id"], expense_category["id"], "250.50", "2026-01-11T18:00:00"
    )
    assert expense["kind"] == "expense"


def test_create_transaction_validation(client, auth_headers):
    account = _create_account(client, auth_headers)
    category = _first_category(client, auth_headers, "expense")

    # Нулевая сумма
    response = client.post(
        f"{BASE}/transactions",
        json={
            "accountId": account["id"],
            "categoryId": category["id"],
            "amount": "0",
            "occurredAt": "2026-01-10T12:00:00",
        },
        headers=auth_headers,
    )
    assert response.status_code == 422

    # Несуществующий счёт
    response = client.post(
        f"{BASE}/transactions",
        json={
            "accountId": 99999,
            "categoryId": category["id"],
            "amount": "10",
            "occurredAt": "2026-01-10T12:00:00",
        },
        headers=auth_headers,
    )
    assert response.status_code == 404

    # Архивный счёт
    archived = _create_account(client, auth_headers, name="Старый")
    client.patch(
        f"{BASE}/accounts/{archived['id']}", json={"isArchived": True}, headers=auth_headers
    )
    response = client.post(
        f"{BASE}/transactions",
        json={
            "accountId": archived["id"],
            "categoryId": category["id"],
            "amount": "10",
            "occurredAt": "2026-01-10T12:00:00",
        },
        headers=auth_headers,
    )
    assert response.status_code == 400


def test_update_transaction_syncs_kind_and_fields(client, auth_headers):
    account = _create_account(client, auth_headers)
    income_category = _first_category(client, auth_headers, "income")
    expense_category = _first_category(client, auth_headers, "expense")
    transaction = _create_transaction(
        client, auth_headers, account["id"], income_category["id"], "100", "2026-01-10T12:00:00"
    )

    response = client.patch(
        f"{BASE}/transactions/{transaction['id']}",
        json={
            "categoryId": expense_category["id"],
            "amount": "42.42",
            "comment": "Исправлено",
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["kind"] == "expense"
    assert updated["categoryId"] == expense_category["id"]
    assert _d(updated["amount"]) == Decimal("42.42")
    assert updated["comment"] == "Исправлено"

    # PATCH без comment не затирает его (exclude_unset)
    response = client.patch(
        f"{BASE}/transactions/{transaction['id']}",
        json={"amount": "43.00"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["comment"] == "Исправлено"


def test_delete_transaction(client, auth_headers):
    account = _create_account(client, auth_headers)
    category = _first_category(client, auth_headers, "expense")
    transaction = _create_transaction(
        client, auth_headers, account["id"], category["id"], "10", "2026-01-10T12:00:00"
    )
    response = client.delete(f"{BASE}/transactions/{transaction['id']}", headers=auth_headers)
    assert response.status_code == 204
    response = client.get(f"{BASE}/transactions/{transaction['id']}", headers=auth_headers)
    assert response.status_code == 404


def test_list_transactions_filters_and_sums(client, auth_headers):
    account = _create_account(client, auth_headers)
    second_account = _create_account(client, auth_headers, name="Карта", type="card")
    income_category = _first_category(client, auth_headers, "income")
    expense_category = _first_category(client, auth_headers, "expense")

    _create_transaction(
        client,
        auth_headers,
        account["id"],
        income_category["id"],
        "1000.00",
        "2026-01-05T10:00:00",
        comment="Зарплата за январь",
    )
    _create_transaction(
        client,
        auth_headers,
        account["id"],
        expense_category["id"],
        "200.00",
        "2026-02-03T12:00:00",
        comment="Продукты",
    )
    _create_transaction(
        client,
        auth_headers,
        second_account["id"],
        expense_category["id"],
        "50.00",
        "2026-02-10T12:00:00",
        comment="Такси",
    )

    # Все операции: сортировка по дате desc и суммы
    response = client.get(f"{BASE}/transactions", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 3
    assert [_d(item["amount"]) for item in data["items"]] == [
        Decimal("50.00"),
        Decimal("200.00"),
        Decimal("1000.00"),
    ]
    assert _d(data["sumIncome"]) == Decimal("1000.00")
    assert _d(data["sumExpense"]) == Decimal("250.00")

    # Фильтр по типу
    data = client.get(
        f"{BASE}/transactions", params={"kind": "expense"}, headers=auth_headers
    ).json()
    assert data["total"] == 2
    assert data["items"][0]["kind"] == "expense"

    # Фильтр по периоду (включительно)
    data = client.get(
        f"{BASE}/transactions",
        params={"dateFrom": "2026-02-01", "dateTo": "2026-02-28"},
        headers=auth_headers,
    ).json()
    assert data["total"] == 2
    assert _d(data["sumExpense"]) == Decimal("250.00")

    # Фильтр по счёту и категории
    data = client.get(
        f"{BASE}/transactions", params={"accountId": second_account["id"]}, headers=auth_headers
    ).json()
    assert data["total"] == 1
    assert data["items"][0]["comment"] == "Такси"

    data = client.get(
        f"{BASE}/transactions", params={"categoryId": income_category["id"]}, headers=auth_headers
    ).json()
    assert data["total"] == 1

    # Поиск по комментарию (в SQLite ilike не знает регистр кириллицы,
    # поэтому ищем по подстроке, совпадающей по регистру в обоих диалектах)
    data = client.get(f"{BASE}/transactions", params={"q": "январь"}, headers=auth_headers).json()
    assert data["total"] == 1
    assert data["items"][0]["comment"] == "Зарплата за январь"

    # Пагинация
    data = client.get(
        f"{BASE}/transactions", params={"limit": 1, "offset": 1}, headers=auth_headers
    ).json()
    assert data["total"] == 3
    assert data["limit"] == 1
    assert data["offset"] == 1
    assert [_d(item["amount"]) for item in data["items"]] == [Decimal("200.00")]


# ============================================================
# ОТЧЁТЫ
# ============================================================


def _seed_report_data(client, headers):
    account = _create_account(client, headers)
    income_category = _first_category(client, headers, "income")
    expense_category = _first_category(client, headers, "expense")
    _create_transaction(
        client, headers, account["id"], income_category["id"], "1000.00", "2026-01-15T10:00:00"
    )
    _create_transaction(
        client, headers, account["id"], expense_category["id"], "300.00", "2026-01-20T10:00:00"
    )
    _create_transaction(
        client, headers, account["id"], expense_category["id"], "200.00", "2026-03-05T10:00:00"
    )
    return account, income_category, expense_category


def test_report_summary(client, auth_headers):
    _seed_report_data(client, auth_headers)

    response = client.get(f"{BASE}/reports/summary", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert _d(data["income"]) == Decimal("1000.00")
    assert _d(data["expense"]) == Decimal("500.00")
    assert _d(data["balance"]) == Decimal("500.00")
    assert data["transactionsCount"] == 3

    # За период только январь
    data = client.get(
        f"{BASE}/reports/summary",
        params={"dateFrom": "2026-01-01", "dateTo": "2026-01-31"},
        headers=auth_headers,
    ).json()
    assert _d(data["income"]) == Decimal("1000.00")
    assert _d(data["expense"]) == Decimal("300.00")
    assert data["transactionsCount"] == 2


def test_report_by_category(client, auth_headers):
    _seed_report_data(client, auth_headers)

    response = client.get(
        f"{BASE}/reports/by-category", params={"kind": "expense"}, headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["kind"] == "expense"
    assert _d(data["total"]) == Decimal("500.00")
    assert len(data["items"]) == 1
    item = data["items"][0]
    assert _d(item["amount"]) == Decimal("500.00")
    assert item["share"] == 100.0

    income = client.get(
        f"{BASE}/reports/by-category", params={"kind": "income"}, headers=auth_headers
    ).json()
    assert _d(income["total"]) == Decimal("1000.00")
    assert income["items"][0]["share"] == 100.0


def test_report_by_category_shares(client, auth_headers):
    account = _create_account(client, auth_headers)
    first = client.post(
        f"{BASE}/categories", json={"name": "Кафе", "kind": "expense"}, headers=auth_headers
    ).json()
    second = client.post(
        f"{BASE}/categories", json={"name": "Кино", "kind": "expense"}, headers=auth_headers
    ).json()
    _create_transaction(
        client, auth_headers, account["id"], first["id"], "300.00", "2026-01-10T12:00:00"
    )
    _create_transaction(
        client, auth_headers, account["id"], second["id"], "100.00", "2026-01-11T12:00:00"
    )

    data = client.get(
        f"{BASE}/reports/by-category", params={"kind": "expense"}, headers=auth_headers
    ).json()
    assert [item["name"] for item in data["items"]] == ["Кафе", "Кино"]
    assert data["items"][0]["share"] == 75.0
    assert data["items"][1]["share"] == 25.0


def _create_category(client, headers, name, kind="expense", parent_id=None):
    payload = {"name": name, "kind": kind}
    if parent_id is not None:
        payload["parentId"] = parent_id
    response = client.post(f"{BASE}/categories", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _seed_category_tree(client, headers):
    """Дерево расходов: Еда → Кафе → Кофейни, Поездки → Такси.

    Свои операции: Еда 25, Кафе 100, Кофейни 50, Такси 200 (итого 375).
    """
    account = _create_account(client, headers)
    food = _create_category(client, headers, "Еда")
    cafe = _create_category(client, headers, "Кафе", parent_id=food["id"])
    coffee = _create_category(client, headers, "Кофейни", parent_id=cafe["id"])
    transport = _create_category(client, headers, "Поездки")
    taxi = _create_category(client, headers, "Такси", parent_id=transport["id"])
    for category, amount in (
        (food, "25.00"),
        (cafe, "100.00"),
        (coffee, "50.00"),
        (taxi, "200.00"),
    ):
        _create_transaction(
            client, headers, account["id"], category["id"], amount, "2026-01-10T12:00:00"
        )
    return {
        "food": food,
        "cafe": cafe,
        "coffee": coffee,
        "transport": transport,
        "taxi": taxi,
    }


def _report(client, headers, **params):
    response = client.get(f"{BASE}/reports/by-category", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_report_by_category_level_parent(client, auth_headers):
    tree = _seed_category_tree(client, auth_headers)

    # По умолчанию (level=all) — плоско, суммы по своим операциям
    flat = _report(client, auth_headers, kind="expense")
    assert [item["name"] for item in flat["items"]] == ["Такси", "Кафе", "Кофейни", "Еда"]
    assert [_d(item["amount"]) for item in flat["items"]] == [
        Decimal("200.00"),
        Decimal("100.00"),
        Decimal("50.00"),
        Decimal("25.00"),
    ]
    assert _d(flat["total"]) == Decimal("375.00")

    # level=parent — агрегат по поддереву в корневые категории
    grouped = _report(client, auth_headers, kind="expense", level="parent")
    assert _d(grouped["total"]) == Decimal("375.00")
    assert [item["name"] for item in grouped["items"]] == ["Поездки", "Еда"]
    assert [_d(item["amount"]) for item in grouped["items"]] == [
        Decimal("200.00"),
        Decimal("175.00"),
    ]
    assert [item["share"] for item in grouped["items"]] == [53.33, 46.67]
    # Сумма родителя = свои операции (25) + дети (100 + 50)
    assert grouped["items"][1]["categoryId"] == tree["food"]["id"]
    assert _d(grouped["items"][1]["amount"]) == Decimal("175.00")
    # Общий итог не зависит от детализации
    assert _d(grouped["total"]) == _d(flat["total"])
    assert grouped["kind"] == "expense"

    # includeChildren=false без rootId — только корневые категории (свои операции)
    roots = _report(client, auth_headers, kind="expense", level="parent", includeChildren=False)
    assert [item["name"] for item in roots["items"]] == ["Еда"]
    assert _d(roots["items"][0]["amount"]) == Decimal("25.00")
    assert _d(roots["total"]) == Decimal("25.00")

    # level=all + includeChildren=false — плоский список корней
    flat_roots = _report(client, auth_headers, kind="expense", includeChildren=False)
    assert [item["name"] for item in flat_roots["items"]] == ["Еда"]
    assert _d(flat_roots["total"]) == Decimal("25.00")


def test_report_by_category_root_subtree(client, auth_headers):
    tree = _seed_category_tree(client, auth_headers)
    food_id = tree["food"]["id"]

    # rootId — только поддерево выбранной категории (сама + потомки)
    subtree = _report(client, auth_headers, kind="expense", rootId=food_id)
    assert [item["name"] for item in subtree["items"]] == ["Кафе", "Кофейни", "Еда"]
    assert [_d(item["amount"]) for item in subtree["items"]] == [
        Decimal("100.00"),
        Decimal("50.00"),
        Decimal("25.00"),
    ]
    assert _d(subtree["total"]) == Decimal("175.00")
    assert "Поездки" not in {item["name"] for item in subtree["items"]}

    # rootId + level=parent — одна строка: корень с суммой всего поддерева
    rolled = _report(client, auth_headers, kind="expense", rootId=food_id, level="parent")
    assert len(rolled["items"]) == 1
    assert [item["name"] for item in rolled["items"]] == ["Еда"]
    assert rolled["items"][0]["categoryId"] == food_id
    assert _d(rolled["items"][0]["amount"]) == Decimal("175.00")
    assert rolled["items"][0]["share"] == 100.0
    assert _d(rolled["total"]) == Decimal("175.00")

    # rootId + includeChildren=false — только операции самой категории
    only_root = _report(client, auth_headers, kind="expense", rootId=food_id, includeChildren=False)
    assert [item["name"] for item in only_root["items"]] == ["Еда"]
    assert _d(only_root["items"][0]["amount"]) == Decimal("25.00")
    assert _d(only_root["total"]) == Decimal("25.00")

    only_root_grouped = _report(
        client, auth_headers, kind="expense", rootId=food_id, level="parent", includeChildren=False
    )
    assert [item["name"] for item in only_root_grouped["items"]] == ["Еда"]
    assert _d(only_root_grouped["total"]) == Decimal("25.00")

    # Лист как корень — отчёт по нему самому
    leaf = _report(client, auth_headers, kind="expense", rootId=tree["taxi"]["id"])
    assert [item["name"] for item in leaf["items"]] == ["Такси"]
    assert _d(leaf["total"]) == Decimal("200.00")

    # Вид отчёта не совпадает с видом категории — пусто
    mismatch = _report(client, auth_headers, kind="income", rootId=food_id)
    assert mismatch["items"] == []
    assert _d(mismatch["total"]) == Decimal("0.00")


def test_report_by_category_root_validation(client, auth_headers, second_user_headers):
    tree = _seed_category_tree(client, auth_headers)
    food_id = tree["food"]["id"]

    # Чужая категория — 404
    foreign = client.get(
        f"{BASE}/reports/by-category",
        params={"kind": "expense", "rootId": food_id},
        headers=second_user_headers,
    )
    assert foreign.status_code == 404

    # Несуществующая категория — 404
    missing = client.get(
        f"{BASE}/reports/by-category",
        params={"kind": "expense", "rootId": 999999},
        headers=auth_headers,
    )
    assert missing.status_code == 404

    # Некорректные параметры — 422
    invalid_level = client.get(
        f"{BASE}/reports/by-category",
        params={"kind": "expense", "level": "children"},
        headers=auth_headers,
    )
    assert invalid_level.status_code == 422
    invalid_root = client.get(
        f"{BASE}/reports/by-category",
        params={"kind": "expense", "rootId": 0},
        headers=auth_headers,
    )
    assert invalid_root.status_code == 422


def test_report_monthly(client, auth_headers):
    _seed_report_data(client, auth_headers)

    response = client.get(f"{BASE}/reports/monthly", params={"year": 2026}, headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["year"] == 2026
    months = data["months"]
    assert len(months) == 12
    assert months[0]["label"] == "Янв"
    assert _d(months[0]["income"]) == Decimal("1000.00")
    assert _d(months[0]["expense"]) == Decimal("300.00")
    assert _d(months[0]["balance"]) == Decimal("700.00")
    assert _d(months[1]["income"]) == Decimal("0.00")
    assert _d(months[2]["expense"]) == Decimal("200.00")
    assert _d(months[2]["balance"]) == Decimal("-200.00")

    # Другой год — пусто
    other = client.get(
        f"{BASE}/reports/monthly", params={"year": 2025}, headers=auth_headers
    ).json()
    assert all(_d(m["balance"]) == Decimal("0.00") for m in other["months"])


def test_report_daily(client, auth_headers):
    _seed_report_data(client, auth_headers)

    # По умолчанию — расходы, все дни по возрастанию даты
    response = client.get(f"{BASE}/reports/daily", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["kind"] == "expense"
    assert _d(data["total"]) == Decimal("500.00")
    assert [(p["date"], _d(p["amount"])) for p in data["items"]] == [
        ("2026-01-20", Decimal("300.00")),
        ("2026-03-05", Decimal("200.00")),
    ]

    # За период — только январь
    january = client.get(
        f"{BASE}/reports/daily",
        params={"dateFrom": "2026-01-01", "dateTo": "2026-01-31"},
        headers=auth_headers,
    ).json()
    assert _d(january["total"]) == Decimal("300.00")
    assert [p["date"] for p in january["items"]] == ["2026-01-20"]

    # Статистика по доходам
    income = client.get(
        f"{BASE}/reports/daily", params={"kind": "income"}, headers=auth_headers
    ).json()
    assert income["kind"] == "income"
    assert _d(income["total"]) == Decimal("1000.00")
    assert [(p["date"], _d(p["amount"])) for p in income["items"]] == [
        ("2026-01-15", Decimal("1000.00"))
    ]


def test_report_daily_sums_same_day(client, auth_headers):
    account = _create_account(client, auth_headers)
    category = _first_category(client, auth_headers, "expense")
    _create_transaction(
        client, auth_headers, account["id"], category["id"], "100.00", "2026-02-10T09:00:00"
    )
    _create_transaction(
        client, auth_headers, account["id"], category["id"], "50.50", "2026-02-10T18:30:00"
    )
    _create_transaction(
        client, auth_headers, account["id"], category["id"], "20.00", "2026-02-11T08:00:00"
    )

    data = client.get(f"{BASE}/reports/daily", headers=auth_headers).json()
    assert _d(data["total"]) == Decimal("170.50")
    assert [(p["date"], _d(p["amount"])) for p in data["items"]] == [
        ("2026-02-10", Decimal("150.50")),
        ("2026-02-11", Decimal("20.00")),
    ]


def test_report_daily_isolation(client, auth_headers, second_user_headers):
    _seed_report_data(client, auth_headers)

    data = client.get(f"{BASE}/reports/daily", headers=second_user_headers).json()
    assert data["items"] == []
    assert _d(data["total"]) == Decimal("0.00")


# ============================================================
# ИЗОЛЯЦИЯ ПО ПОЛЬЗОВАТЕЛЯМ
# ============================================================


def test_user_isolation_accounts_and_transactions(client, auth_headers, second_user_headers):
    account = _create_account(client, auth_headers)
    category = _first_category(client, auth_headers, "expense")
    transaction = _create_transaction(
        client, auth_headers, account["id"], category["id"], "100", "2026-01-10T12:00:00"
    )

    # Второй пользователь не видит чужие данные
    assert client.get(f"{BASE}/accounts", headers=second_user_headers).json() == []
    assert client.get(f"{BASE}/transactions", headers=second_user_headers).json()["total"] == 0
    assert (
        client.get(f"{BASE}/reports/summary", headers=second_user_headers).json()[
            "transactionsCount"
        ]
        == 0
    )

    # И не может ими управлять / использовать чужие ссылки
    assert (
        client.patch(
            f"{BASE}/accounts/{account['id']}", json={"name": "X"}, headers=second_user_headers
        ).status_code
        == 404
    )
    assert (
        client.delete(f"{BASE}/accounts/{account['id']}", headers=second_user_headers).status_code
        == 404
    )
    assert (
        client.delete(
            f"{BASE}/transactions/{transaction['id']}", headers=second_user_headers
        ).status_code
        == 404
    )

    second_account = _create_account(client, second_user_headers, name="Чужой кошелёк")
    response = client.post(
        f"{BASE}/transactions",
        json={
            "accountId": second_account["id"],
            "categoryId": category["id"],  # категория первого пользователя
            "amount": "10",
            "occurredAt": "2026-01-10T12:00:00",
        },
        headers=second_user_headers,
    )
    assert response.status_code == 404


def test_tz_aware_occurred_at_is_normalized_to_naive_utc(client, auth_headers):
    account = _create_account(client, auth_headers)
    category = _first_category(client, auth_headers, "expense")
    transaction = _create_transaction(
        client, auth_headers, account["id"], category["id"], "10", "2026-01-10T15:00:00+03:00"
    )
    assert transaction["occurredAt"] == "2026-01-10T12:00:00"


def test_accounting_does_not_touch_public_tables(db_session, client, auth_headers):
    """Таблицы бухгалтерии лежат в отдельной схеме (в SQLite — отдельные префиксы acc_)."""
    from app.modules.accounting.models import Account, Category, Transaction
    from sqlalchemy import inspect

    inspector = inspect(db_session.get_bind())
    table_names = set(inspector.get_table_names())
    assert {"acc_accounts", "acc_categories", "acc_transactions"} <= table_names
    # Таблицы доставки на месте
    assert {"users", "shifts", "orders", "deliveries"} <= table_names
    # Модели используют схему accounting (в SQLite транслируется в main)
    assert Account.__table__.schema == "accounting"
    assert Category.__table__.schema == "accounting"
    assert Transaction.__table__.schema == "accounting"


# ============================================================
# НАКОПИТЕЛЬНЫЙ СЧЁТ «СЕЙВ»: ПАРАМЕТРЫ ПРОЦЕНТОВ (API)
# ============================================================


def test_bank_account_type_is_rejected(client, auth_headers):
    """Тип bank убран: допустимы cash | card | savings."""
    response = client.post(
        f"{BASE}/accounts",
        json={"name": "Банк", "type": "bank"},
        headers=auth_headers,
    )
    assert response.status_code == 422

    account = _create_account(client, auth_headers)
    response = client.patch(
        f"{BASE}/accounts/{account['id']}", json={"type": "bank"}, headers=auth_headers
    )
    assert response.status_code == 422


def test_savings_account_interest_fields_roundtrip(client, auth_headers):
    account = _create_account(
        client,
        auth_headers,
        name="Сейв",
        type="savings",
        initialBalance="1000.00",
        interestRate="13",
        interestRatePromo="15.5",
        promoUntil="2026-02-01",
        interestRateConditional="16",
        conditionType="daily_spend",
        conditionAmount="5000",
    )
    assert account["type"] == "savings"
    assert _d(account["interestRate"]) == Decimal("13")
    assert _d(account["interestRatePromo"]) == Decimal("15.5")
    assert account["promoUntil"] == "2026-02-01"
    assert _d(account["interestRateConditional"]) == Decimal("16")
    assert account["interestPayout"] == "daily"
    assert account["conditionType"] == "daily_spend"
    assert _d(account["conditionAmount"]) == Decimal("5000")
    assert account["conditionAccountId"] is None

    listed = client.get(f"{BASE}/accounts", headers=auth_headers).json()
    assert _d(listed[0]["interestRate"]) == Decimal("13")


def test_savings_patch_clears_nullable_interest_fields(client, auth_headers):
    account = _create_account(
        client,
        auth_headers,
        name="Сейв",
        type="savings",
        interestRate="13",
        interestRatePromo="15",
        promoUntil="2026-02-01",
        interestRateConditional="16",
        conditionAmount="5000",
    )
    # Явный null очищает значение, не переданные поля остаются
    response = client.patch(
        f"{BASE}/accounts/{account['id']}",
        json={"interestRatePromo": None, "promoUntil": None, "conditionAmount": None},
        headers=auth_headers,
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["interestRatePromo"] is None
    assert updated["promoUntil"] is None
    assert updated["conditionAmount"] is None
    assert _d(updated["interestRate"]) == Decimal("13")
    assert _d(updated["interestRateConditional"]) == Decimal("16")

    # PATCH только имени не затирает ставки (exclude_unset)
    response = client.patch(
        f"{BASE}/accounts/{account['id']}", json={"name": "Сейв 2"}, headers=auth_headers
    )
    assert response.status_code == 200
    assert _d(response.json()["interestRate"]) == Decimal("13")


def test_savings_interest_rate_validation(client, auth_headers):
    response = client.post(
        f"{BASE}/accounts",
        json={"name": "Сейв", "type": "savings", "interestRate": "-1"},
        headers=auth_headers,
    )
    assert response.status_code == 422

    response = client.post(
        f"{BASE}/accounts",
        json={"name": "Сейв", "type": "savings", "interestRate": "1001"},
        headers=auth_headers,
    )
    assert response.status_code == 422

    response = client.post(
        f"{BASE}/accounts",
        json={"name": "Сейв", "type": "savings", "interestPayout": "monthly"},
        headers=auth_headers,
    )
    assert response.status_code == 422

    response = client.post(
        f"{BASE}/accounts",
        json={"name": "Сейв", "type": "savings", "conditionType": "unknown"},
        headers=auth_headers,
    )
    assert response.status_code == 422


def test_savings_condition_account_validation(client, auth_headers, second_user_headers):
    savings = _create_account(client, auth_headers, name="Сейв", type="savings", interestRate="13")
    card = _create_account(client, auth_headers, name="Карта", type="card")

    # Другой свой счёт — можно
    response = client.patch(
        f"{BASE}/accounts/{savings['id']}",
        json={"conditionAccountId": card["id"], "conditionType": "daily_spend"},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["conditionAccountId"] == card["id"]

    # Сам себя — 400
    response = client.patch(
        f"{BASE}/accounts/{savings['id']}",
        json={"conditionAccountId": savings["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 400

    # Несуществующий счёт — 404
    response = client.patch(
        f"{BASE}/accounts/{savings['id']}",
        json={"conditionAccountId": 999999},
        headers=auth_headers,
    )
    assert response.status_code == 404

    # Чужой счёт — 404
    foreign = _create_account(client, second_user_headers, name="Чужая карта", type="card")
    response = client.patch(
        f"{BASE}/accounts/{savings['id']}",
        json={"conditionAccountId": foreign["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 404

    # Архивный счёт — 400
    client.patch(f"{BASE}/accounts/{card['id']}", json={"isArchived": True}, headers=auth_headers)
    response = client.patch(
        f"{BASE}/accounts/{savings['id']}",
        json={"conditionAccountId": card["id"]},
        headers=auth_headers,
    )
    assert response.status_code == 400

    # Создание сразу со счётом-условием (архивный — 400)
    response = client.post(
        f"{BASE}/accounts",
        json={
            "name": "Сейв 2",
            "type": "savings",
            "interestRateConditional": "16",
            "conditionAccountId": card["id"],
        },
        headers=auth_headers,
    )
    assert response.status_code == 400


def test_delete_condition_account_clears_reference(client, auth_headers):
    card = _create_account(client, auth_headers, name="Карта", type="card")
    savings = _create_account(
        client,
        auth_headers,
        name="Сейв",
        type="savings",
        interestRate="13",
        interestRateConditional="16",
        conditionAccountId=card["id"],
    )
    assert savings["conditionAccountId"] == card["id"]

    response = client.delete(f"{BASE}/accounts/{card['id']}", headers=auth_headers)
    assert response.status_code == 204

    listed = client.get(f"{BASE}/accounts", headers=auth_headers).json()
    assert listed[0]["id"] == savings["id"]
    assert listed[0]["conditionAccountId"] is None
    # Условная ставка осталась, но условие больше не выполнится
    assert _d(listed[0]["interestRateConditional"]) == Decimal("16")


def test_system_interest_category_is_protected(client, auth_headers):
    categories = _get_categories(client, auth_headers)
    interest = next(c for c in categories if c["isSystem"])

    response = client.patch(
        f"{BASE}/categories/{interest['id']}", json={"isArchived": True}, headers=auth_headers
    )
    assert response.status_code == 400

    response = client.delete(f"{BASE}/categories/{interest['id']}", headers=auth_headers)
    assert response.status_code == 400

    # Переименование системной категории не запрещено
    response = client.patch(
        f"{BASE}/categories/{interest['id']}",
        json={"name": "Проценты"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["isSystem"] is True


def test_transaction_source_is_manual_by_default(client, auth_headers):
    """Клиент не может выставить source/isSystem — операция всегда ручная."""
    account = _create_account(client, auth_headers)
    category = _first_category(client, auth_headers, "expense")
    response = client.post(
        f"{BASE}/transactions",
        json={
            "accountId": account["id"],
            "categoryId": category["id"],
            "amount": "10",
            "occurredAt": "2026-01-10T12:00:00",
            "source": "interest",
            "isSystem": True,
        },
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text
    transaction = response.json()
    assert transaction["source"] == "manual"
    assert transaction["isSystem"] is False

    # Фильтр source работает
    listed = client.get(f"{BASE}/transactions", params={"source": "interest"}, headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()["items"] == []
    listed = client.get(f"{BASE}/transactions", params={"source": "manual"}, headers=auth_headers)
    assert [t["id"] for t in listed.json()["items"]] == [transaction["id"]]
