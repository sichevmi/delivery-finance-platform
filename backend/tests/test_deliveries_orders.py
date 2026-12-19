from app.modules.deliveries.models import Delivery, Order, Shift

ORDER_PAYLOAD = {
    "serviceName": "Яндекс Еда",
    "coefficient": 1.5,
    "deliveryNumber": 7,
    "totalPaidDistance": 12.5,
    "totalIncome": 1500.0,
    "totalExpenses": 400.0,
    "netProfit": 1100.0,
    "totalTimeSeconds": 3600,
    "shopAddress": "ул. Складская, 5",
    "deliveries": [
        {
            "number": 1,
            "clientAddress": "ул. Клиентская, 10",
            "apartment": "42",
            "weight": 3.5,
            "timeToShop": 60,
            "distanceToShop": 1.5,
            "timeReceiving": 30,
            "timeToClient": 180,
            "distanceToClient": 2.5,
            "paidDistanceToClient": 11.0,
            "timeDelivery": 30,
            "tip": 100.0,
        },
        {
            "number": 2,
            "clientAddress": "ул. Вторая, 20",
            "apartment": "7",
            "weight": 2.0,
            "timeToShop": 60,
            "distanceToShop": 1.0,
            "timeReceiving": 20,
            "timeToClient": 120,
            "distanceToClient": 1.0,
            "timeDelivery": 20,
            "tip": 0.0,
        },
    ],
}


def _active_shift_id(client, headers):
    shift = client.post("/api/v1/shifts/start", headers=headers).json()
    response = client.post(f"/api/v1/shifts/{shift['id']}/resume", headers=headers)
    assert response.status_code == 200, response.text
    return shift["id"]


def _create_order(client, headers, payload=None):
    return client.post(
        "/api/v1/orders",
        json=payload if payload is not None else ORDER_PAYLOAD,
        headers=headers,
    )


# ============================================================
# СОЗДАНИЕ ЗАКАЗА
# ============================================================


def test_create_order_without_active_shift_returns_400(client, auth_headers):
    """Заказ нельзя создать без активной смены — 400 (не 500)."""
    response = _create_order(client, auth_headers)
    assert response.status_code == 400


def test_create_order_with_only_paused_shift_returns_400(client, auth_headers):
    """Паузная смена не считается активной — 400 (не 500)."""
    client.post("/api/v1/shifts/start", headers=auth_headers)
    response = _create_order(client, auth_headers)
    assert response.status_code == 400


def test_create_order_creates_order_and_deliveries(client, auth_headers, auth_user, db_session):
    shift_id = _active_shift_id(client, auth_headers)

    response = _create_order(client, auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["shiftId"] == shift_id
    assert data["serviceName"] == "Яндекс Еда"
    assert data["coefficient"] == 1.5
    assert data["deliveryNumber"] == 7
    assert data["totalPaidDistance"] == 12.5
    assert data["totalIncome"] == 1500.0
    assert data["totalExpenses"] == 400.0
    assert data["netProfit"] == 1100.0
    assert data["totalTimeSeconds"] == 3600
    assert data["shopAddress"] == "ул. Складская, 5"
    assert data["status"] == "active"

    db_session.expire_all()
    order = db_session.query(Order).filter(Order.id == data["id"]).first()
    assert order is not None
    assert order.user_id == auth_user.id
    assert order.shift_id == shift_id
    assert order.is_synced is True
    assert order.status == "active"

    deliveries = db_session.query(Delivery).filter(Delivery.order_id == order.id).all()
    assert len(deliveries) == 2
    by_number = {d.number: d for d in deliveries}
    first = by_number[1]
    assert first.client_address == "ул. Клиентская, 10"
    assert first.apartment == "42"
    assert first.weight == 3.5
    assert first.time_to_shop == 60
    assert first.distance_to_shop == 1.5
    assert first.time_receiving == 30
    assert first.time_to_client == 180
    assert first.distance_to_client == 2.5
    assert first.paid_distance_to_client == 11.0
    assert first.time_delivery == 30
    assert first.tip == 100.0
    assert first.status == "completed"
    assert first.is_synced is True

    # Платный пробег не передан — остаётся NULL (обычный режим)
    second = by_number[2]
    assert second.paid_distance_to_client is None


def test_create_order_increments_shift_counters(client, auth_headers, db_session):
    shift_id = _active_shift_id(client, auth_headers)

    first = _create_order(client, auth_headers)
    second = _create_order(client, auth_headers)
    assert first.status_code == 200
    assert second.status_code == 200

    db_session.expire_all()
    shift = db_session.query(Shift).filter(Shift.id == shift_id).first()
    assert shift.orders_count == 2
    assert shift.total_income == 3000.0
    assert shift.total_expenses == 800.0
    assert shift.net_profit == 2200.0
    assert shift.total_paid_distance == 25.0


def test_create_order_defaults(client, auth_headers):
    """Минимальный payload заполняется значениями по умолчанию."""
    _active_shift_id(client, auth_headers)
    response = _create_order(client, auth_headers, payload={})
    assert response.status_code == 200
    data = response.json()
    assert data["serviceName"] == "Заказ"
    assert data["coefficient"] == 1.0
    assert data["deliveryNumber"] == 1
    assert data["totalPaidDistance"] == 0.0
    assert data["totalIncome"] == 0.0
    assert data["totalExpenses"] == 0.0
    assert data["netProfit"] == 0.0
    assert data["totalTimeSeconds"] == 0
    assert data["shopAddress"] == ""
    assert data["status"] == "active"


def test_create_order_requires_auth(client):
    response = client.post("/api/v1/orders", json=ORDER_PAYLOAD)
    assert response.status_code in (401, 403)


# ============================================================
# ЗАВЕРШЕНИЕ ЗАКАЗА
# ============================================================


def test_complete_order_marks_completed(client, auth_headers, db_session):
    _active_shift_id(client, auth_headers)
    order_id = _create_order(client, auth_headers).json()["id"]

    response = client.post(f"/api/v1/orders/{order_id}/complete", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "order": {"id": order_id, "status": "completed"}}

    db_session.expire_all()
    order = db_session.query(Order).filter(Order.id == order_id).first()
    assert order.status == "completed"


def test_complete_order_twice_returns_400(client, auth_headers):
    """Повторное завершение заказа — 400 (не 500)."""
    _active_shift_id(client, auth_headers)
    order_id = _create_order(client, auth_headers).json()["id"]

    first = client.post(f"/api/v1/orders/{order_id}/complete", headers=auth_headers)
    assert first.status_code == 200
    second = client.post(f"/api/v1/orders/{order_id}/complete", headers=auth_headers)
    assert second.status_code == 400


def test_complete_order_not_found_returns_404(client, auth_headers):
    response = client.post("/api/v1/orders/999999/complete", headers=auth_headers)
    assert response.status_code == 404


def test_other_user_cannot_complete_order(client, auth_headers, second_user_headers):
    _active_shift_id(client, auth_headers)
    order_id = _create_order(client, auth_headers).json()["id"]

    response = client.post(f"/api/v1/orders/{order_id}/complete", headers=second_user_headers)
    assert response.status_code == 404
