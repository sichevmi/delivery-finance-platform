from datetime import datetime, timedelta, timezone

from app.modules.deliveries.models import Delivery, Order, Shift
from app.modules.deliveries.router import _iso_utc, _parse_dt

ORDER_PAYLOAD = {
    "serviceName": "Яндекс Еда",
    "coefficient": 1.5,
    "deliveryNumber": 7,
    "totalDistance": 12.5,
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
            "paidDistanceNoBypass": 11.0,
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


def _order_payload(**overrides):
    payload = dict(ORDER_PAYLOAD)
    payload.update(overrides)
    return payload


def _create_in_progress_order(client, headers, client_uuid="11111111-2222-4333-8444-555555555555"):
    payload = _order_payload(clientUuid=client_uuid, status="in_progress")
    response = _create_order(client, headers, payload)
    assert response.status_code == 200, response.text
    return response.json()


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
    # total_distance пересчитывается по доставкам:
    # distanceToShop первой (1.5) + sum(distanceToClient) (2.5 + 1.0) = 5.0
    assert data["totalDistance"] == 5.0
    assert data["totalIncome"] == 1500.0
    assert data["totalExpenses"] == 400.0
    assert data["netProfit"] == 1100.0
    assert data["totalTimeSeconds"] == 3600
    assert data["shopAddress"] == "ул. Складская, 5"
    # Legacy-заказ без clientUuid создаётся сразу завершённым
    assert data["status"] == "completed"

    db_session.expire_all()
    order = db_session.query(Order).filter(Order.id == data["id"]).first()
    assert order is not None
    assert order.user_id == auth_user.id
    assert order.shift_id == shift_id
    assert order.status == "completed"
    assert order.client_uuid is None

    deliveries = db_session.query(Delivery).filter(Delivery.order_id == order.id).all()
    assert len(deliveries) == 2
    by_number = {d.number: d for d in deliveries}
    first = by_number[1]
    assert first.weight == 3.5
    assert first.distance_to_shop == 1.5
    assert first.distance_to_client == 2.5
    assert first.paid_distance_no_bypass == 11.0
    assert first.tip == 100.0
    assert first.status == "completed"

    # Платный пробег не передан — остаётся NULL (обычный режим)
    second = by_number[2]
    assert second.paid_distance_no_bypass is None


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
    # 2 заказа × total_distance 5.0 (1.5 + 2.5 + 1.0)
    assert shift.total_distance == 10.0


def test_create_order_defaults(client, auth_headers):
    """Минимальный payload заполняется значениями по умолчанию."""
    _active_shift_id(client, auth_headers)
    response = _create_order(client, auth_headers, payload={})
    assert response.status_code == 200
    data = response.json()
    assert data["serviceName"] == "Заказ"
    assert data["coefficient"] == 1.0
    assert data["deliveryNumber"] == 1
    assert data["totalDistance"] == 0.0
    assert data["totalIncome"] == 0.0
    assert data["totalExpenses"] == 0.0
    assert data["netProfit"] == 0.0
    assert data["totalTimeSeconds"] == 0
    assert data["shopAddress"] == ""
    assert data["status"] == "completed"


def test_create_order_requires_auth(client):
    response = client.post("/api/v1/orders", json=ORDER_PAYLOAD)
    assert response.status_code in (401, 403)


# ============================================================
# ЗАВЕРШЕНИЕ ЗАКАЗА
# ============================================================


def test_complete_order_marks_completed(client, auth_headers, db_session):
    _active_shift_id(client, auth_headers)
    order_id = _create_in_progress_order(client, auth_headers)["id"]

    response = client.post(f"/api/v1/orders/{order_id}/complete", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "order": {"id": order_id, "status": "completed"}}

    db_session.expire_all()
    order = db_session.query(Order).filter(Order.id == order_id).first()
    assert order.status == "completed"


def test_complete_order_accrues_shift_once(client, auth_headers, db_session):
    shift_id = _active_shift_id(client, auth_headers)
    _create_in_progress_order(client, auth_headers)

    db_session.expire_all()
    shift = db_session.query(Shift).filter(Shift.id == shift_id).first()
    # in_progress заказ в смену не начисляется
    assert shift.orders_count == 0
    assert shift.total_income == 0.0

    order_id = _create_in_progress_order(
        client, auth_headers, client_uuid="22222222-3333-4444-8555-666666666666"
    )["id"]
    response = client.post(f"/api/v1/orders/{order_id}/complete", headers=auth_headers)
    assert response.status_code == 200

    db_session.expire_all()
    shift = db_session.query(Shift).filter(Shift.id == shift_id).first()
    assert shift.orders_count == 1
    assert shift.total_income == 1500.0
    assert shift.total_expenses == 400.0
    assert shift.net_profit == 1100.0
    assert shift.total_distance == 5.0  # 1.5 + 2.5 + 1.0

    # Повторное завершение — 400, смена повторно не начисляется
    again = client.post(f"/api/v1/orders/{order_id}/complete", headers=auth_headers)
    assert again.status_code == 400
    db_session.expire_all()
    shift = db_session.query(Shift).filter(Shift.id == shift_id).first()
    assert shift.orders_count == 1
    assert shift.total_income == 1500.0


def test_complete_order_twice_returns_400(client, auth_headers):
    """Повторное завершение заказа — 400 (не 500)."""
    _active_shift_id(client, auth_headers)
    order_id = _create_in_progress_order(client, auth_headers)["id"]

    first = client.post(f"/api/v1/orders/{order_id}/complete", headers=auth_headers)
    assert first.status_code == 200
    second = client.post(f"/api/v1/orders/{order_id}/complete", headers=auth_headers)
    assert second.status_code == 400


def test_complete_order_not_found_returns_404(client, auth_headers):
    response = client.post("/api/v1/orders/999999/complete", headers=auth_headers)
    assert response.status_code == 404


def test_other_user_cannot_complete_order(client, auth_headers, second_user_headers):
    _active_shift_id(client, auth_headers)
    order_id = _create_in_progress_order(client, auth_headers)["id"]

    response = client.post(f"/api/v1/orders/{order_id}/complete", headers=second_user_headers)
    assert response.status_code == 404


# ============================================================
# ТАЙМСТАМПЫ ЗАКАЗА И ДОСТАВОК (start_at / end_at)
# ============================================================


def test_create_order_stores_start_end_at(client, auth_headers, db_session):
    _active_shift_id(client, auth_headers)
    payload = dict(ORDER_PAYLOAD)
    payload["startAt"] = "2026-01-10T09:00:00+00:00"
    payload["endAt"] = "2026-01-10T10:00:00+00:00"
    payload["deliveries"] = [
        {
            "number": 1,
            "weight": 3.5,
            "distanceToShop": 1.5,
            "distanceToClient": 2.5,
            "startAt": "2026-01-10T09:20:00+00:00",
            "endAt": "2026-01-10T09:50:00+00:00",
        },
        {
            "number": 2,
            "weight": 2.0,
            "distanceToShop": 1.0,
            "distanceToClient": 1.0,
        },
    ]

    response = _create_order(client, auth_headers, payload)
    assert response.status_code == 200
    data = response.json()
    assert data["startAt"] == "2026-01-10T09:00:00+00:00"
    assert data["endAt"] == "2026-01-10T10:00:00+00:00"
    # Длительность считается из таймстампов: 1 час == 3600 сек
    assert data["totalTimeSeconds"] == 3600

    db_session.expire_all()
    order = db_session.query(Order).filter(Order.id == data["id"]).first()
    # naive UTC
    assert order.start_at == datetime(2026, 1, 10, 9, 0)
    assert order.end_at == datetime(2026, 1, 10, 10, 0)

    by_number = {
        d.number: d for d in db_session.query(Delivery).filter(Delivery.order_id == order.id).all()
    }
    assert by_number[1].start_at == datetime(2026, 1, 10, 9, 20)
    assert by_number[1].end_at == datetime(2026, 1, 10, 9, 50)
    # Вторая доставка без startAt — start_at остаётся NULL,
    # end_at для completed заполняется текущим временем
    assert by_number[2].start_at is None
    assert by_number[2].end_at is not None


def test_create_order_start_at_falls_back_to_total_time_seconds(client, auth_headers, db_session):
    _active_shift_id(client, auth_headers)
    payload = {
        "totalTimeSeconds": 600,
        "deliveries": [],
        "endAt": "2026-01-10T12:00:00+00:00",
    }
    response = _create_order(client, auth_headers, payload)
    assert response.status_code == 200
    data = response.json()
    assert data["endAt"] == "2026-01-10T12:00:00+00:00"
    assert data["startAt"] == "2026-01-10T11:50:00+00:00"
    assert data["totalTimeSeconds"] == 600

    db_session.expire_all()
    order = db_session.query(Order).filter(Order.id == data["id"]).first()
    assert order.start_at == datetime(2026, 1, 10, 11, 50)
    assert order.end_at == datetime(2026, 1, 10, 12, 0)


def test_complete_order_sets_end_at_when_missing(
    client, auth_headers, auth_user, make_order, db_session
):
    _active_shift_id(client, auth_headers)
    order = make_order(
        auth_user.id,
        status="in_progress",
        start_at=datetime(2026, 1, 10, 9, 0),
        end_at=None,
    )
    response = client.post(f"/api/v1/orders/{order.id}/complete", headers=auth_headers)
    assert response.status_code == 200

    db_session.expire_all()
    updated = db_session.query(Order).filter(Order.id == order.id).first()
    assert updated.end_at is not None


def test_complete_order_keeps_existing_end_at(
    client, auth_headers, auth_user, make_order, db_session
):
    _active_shift_id(client, auth_headers)
    fixed_end = datetime(2026, 1, 10, 10, 0)
    order = make_order(
        auth_user.id,
        status="in_progress",
        start_at=datetime(2026, 1, 10, 9, 0),
        end_at=fixed_end,
    )
    response = client.post(f"/api/v1/orders/{order.id}/complete", headers=auth_headers)
    assert response.status_code == 200

    db_session.expire_all()
    updated = db_session.query(Order).filter(Order.id == order.id).first()
    assert updated.end_at == fixed_end


# ============================================================
# UPSERT ЗАКАЗА ПО clientUuid (план B)
# ============================================================


def test_create_order_with_client_uuid_defaults_to_in_progress(client, auth_headers, db_session):
    shift_id = _active_shift_id(client, auth_headers)
    payload = _order_payload(clientUuid="aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee")
    response = _create_order(client, auth_headers, payload)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["status"] == "in_progress"
    assert data["clientUuid"] == "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"

    # in_progress не начисляется в смену
    db_session.expire_all()
    shift = db_session.query(Shift).filter(Shift.id == shift_id).first()
    assert shift.orders_count == 0
    assert shift.total_income == 0.0


def test_upsert_order_by_client_uuid_is_idempotent(client, auth_headers, db_session):
    _active_shift_id(client, auth_headers)
    client_uuid = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
    payload = _order_payload(clientUuid=client_uuid, status="in_progress")

    first = _create_order(client, auth_headers, payload)
    assert first.status_code == 200

    updated = _order_payload(
        clientUuid=client_uuid,
        status="in_progress",
        totalIncome=1700.0,
        deliveries=[dict(ORDER_PAYLOAD["deliveries"][0], status="cancelled")],
    )
    second = _create_order(client, auth_headers, updated)
    assert second.status_code == 200

    db_session.expire_all()
    orders = db_session.query(Order).filter(Order.client_uuid == client_uuid).all()
    assert len(orders) == 1
    order = orders[0]
    assert order.total_income == 1700.0

    deliveries = db_session.query(Delivery).filter(Delivery.order_id == order.id).all()
    # Доставка 2 отсутствует во втором payload — не удаляется (частичный upsert)
    assert len(deliveries) == 2
    by_number = {d.number: d for d in deliveries}
    assert by_number[1].status == "cancelled"
    assert by_number[2].weight == 2.0


def test_upsert_order_completed_accrues_shift_once(client, auth_headers, db_session):
    shift_id = _active_shift_id(client, auth_headers)
    client_uuid = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"

    in_progress = _order_payload(clientUuid=client_uuid, status="in_progress")
    assert _create_order(client, auth_headers, in_progress).status_code == 200

    completed = _order_payload(clientUuid=client_uuid, status="completed")
    first_complete = _create_order(client, auth_headers, completed)
    assert first_complete.status_code == 200
    repeat_complete = _create_order(client, auth_headers, completed)
    assert repeat_complete.status_code == 200  # идемпотентно

    db_session.expire_all()
    shift = db_session.query(Shift).filter(Shift.id == shift_id).first()
    assert shift.orders_count == 1
    assert shift.total_income == 1500.0
    assert shift.total_expenses == 400.0
    assert shift.net_profit == 1100.0
    assert shift.total_distance == 5.0  # 1.5 + 2.5 + 1.0


def test_upsert_order_cancelled_not_accrued(client, auth_headers, db_session):
    shift_id = _active_shift_id(client, auth_headers)
    client_uuid = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
    payload = _order_payload(clientUuid=client_uuid, status="in_progress")
    assert _create_order(client, auth_headers, payload).status_code == 200

    cancelled = _order_payload(clientUuid=client_uuid, status="cancelled")
    response = _create_order(client, auth_headers, cancelled)
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"

    db_session.expire_all()
    shift = db_session.query(Shift).filter(Shift.id == shift_id).first()
    assert shift.orders_count == 0
    assert shift.total_income == 0.0


def test_upsert_order_terminal_transitions_return_400(client, auth_headers):
    _active_shift_id(client, auth_headers)
    client_uuid = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
    completed = _order_payload(clientUuid=client_uuid, status="completed")
    assert _create_order(client, auth_headers, completed).status_code == 200

    back = _create_order(
        client, auth_headers, _order_payload(clientUuid=client_uuid, status="in_progress")
    )
    assert back.status_code == 400
    cancelled = _create_order(
        client, auth_headers, _order_payload(clientUuid=client_uuid, status="cancelled")
    )
    assert cancelled.status_code == 400


def test_upsert_cancelled_cannot_be_completed(client, auth_headers):
    _active_shift_id(client, auth_headers)
    client_uuid = "bbbbbbbb-cccc-4ddd-8eee-ffffffffffff"
    payload = _order_payload(clientUuid=client_uuid, status="in_progress")
    assert _create_order(client, auth_headers, payload).status_code == 200
    cancelled = _order_payload(clientUuid=client_uuid, status="cancelled")
    assert _create_order(client, auth_headers, cancelled).status_code == 200

    completed = _order_payload(clientUuid=client_uuid, status="completed")
    response = _create_order(client, auth_headers, completed)
    assert response.status_code == 400


def test_create_order_invalid_status_returns_400(client, auth_headers):
    _active_shift_id(client, auth_headers)
    payload = _order_payload(clientUuid="cccccccc-dddd-4eee-8fff-000000000000", status="done")
    response = _create_order(client, auth_headers, payload)
    assert response.status_code == 400


def test_delivery_status_is_saved_from_payload(client, auth_headers):
    _active_shift_id(client, auth_headers)
    payload = _order_payload(
        clientUuid="dddddddd-eeee-4fff-8000-111111111111",
        status="in_progress",
        deliveries=[
            {"number": 1, "weight": 1.0, "status": "in_progress"},
            {"number": 2, "weight": 2.0, "status": "cancelled"},
        ],
    )
    response = _create_order(client, auth_headers, payload)
    assert response.status_code == 200, response.text
    by_number = {d["number"]: d for d in response.json()["deliveries"]}
    assert by_number[1]["status"] == "in_progress"
    assert by_number[2]["status"] == "cancelled"


def test_delivery_invalid_status_returns_400(client, auth_headers):
    _active_shift_id(client, auth_headers)
    payload = _order_payload(
        clientUuid="eeeeeeee-ffff-4aaa-8bbb-222222222222",
        status="in_progress",
        deliveries=[{"number": 1, "status": "lost"}],
    )
    response = _create_order(client, auth_headers, payload)
    assert response.status_code == 400


def test_upsert_order_without_active_shift_allowed_for_existing(client, auth_headers, db_session):
    shift_id = _active_shift_id(client, auth_headers)
    client_uuid = "ffffffff-0000-4111-8222-333333333333"
    payload = _order_payload(clientUuid=client_uuid, status="in_progress")
    assert _create_order(client, auth_headers, payload).status_code == 200

    # Завершаем смену (как автозакрытие в полночь)
    done = client.post(f"/api/v1/shifts/{shift_id}/complete", json={}, headers=auth_headers)
    assert done.status_code == 200

    # Завершение существующего заказа при завершённой смене разрешено
    response = _create_order(
        client, auth_headers, _order_payload(clientUuid=client_uuid, status="completed")
    )
    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["shiftId"] == shift_id

    db_session.expire_all()
    shift = db_session.query(Shift).filter(Shift.id == shift_id).first()
    assert shift.orders_count == 1
    assert shift.total_income == 1500.0


def test_complete_order_with_completed_shift_accrues(
    client, auth_headers, auth_user, make_shift, make_order, db_session
):
    shift = make_shift(auth_user.id, status="completed")
    order = make_order(
        auth_user.id,
        shift_id=shift.id,
        status="in_progress",
        total_income=500.0,
        total_expenses=100.0,
        net_profit=400.0,
        total_distance=5.0,
    )
    response = client.post(f"/api/v1/orders/{order.id}/complete", headers=auth_headers)
    assert response.status_code == 200

    db_session.expire_all()
    updated_shift = db_session.query(Shift).filter(Shift.id == shift.id).first()
    assert updated_shift.orders_count == 1
    assert updated_shift.total_income == 500.0


# ============================================================
# GET /orders (история и незавершённые)
# ============================================================


def test_list_orders_default_returns_history_only(client, auth_headers, auth_user, make_order):
    make_order(auth_user.id, status="completed", service_name="Завершённый")
    make_order(auth_user.id, status="cancelled", service_name="Отменённый")
    make_order(auth_user.id, status="in_progress", service_name="В работе")
    make_order(auth_user.id, status="paused", service_name="На паузе")

    response = client.get("/api/v1/orders", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["total"] == 2
    names = {o["serviceName"] for o in data["orders"]}
    assert names == {"Завершённый", "Отменённый"}


def test_list_orders_filter_unfinished(client, auth_headers, auth_user, make_order):
    make_order(auth_user.id, status="completed")
    make_order(
        auth_user.id,
        status="in_progress",
        client_uuid="11111111-1111-4111-8111-111111111111",
    )
    make_order(auth_user.id, status="paused")

    response = client.get(
        "/api/v1/orders",
        params={"status": "in_progress,paused"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 2
    assert all(o["status"] in ("in_progress", "paused") for o in data["orders"])


def test_list_orders_pagination(client, auth_headers, auth_user, make_order):
    for i in range(5):
        make_order(
            auth_user.id,
            status="completed",
            start_at=datetime(2026, 1, 10, 9 + i, 0),
        )

    first = client.get("/api/v1/orders", params={"limit": 2, "offset": 0}, headers=auth_headers)
    assert first.status_code == 200
    assert first.json()["total"] == 5
    assert len(first.json()["orders"]) == 2

    second = client.get("/api/v1/orders", params={"limit": 2, "offset": 4}, headers=auth_headers)
    assert second.status_code == 200
    assert len(second.json()["orders"]) == 1


def test_list_orders_isolates_other_users(client, auth_headers, auth_user, second_user, make_order):
    make_order(auth_user.id, status="completed")
    make_order(second_user.id, status="completed")
    response = client.get("/api/v1/orders", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["total"] == 1


def test_list_orders_invalid_status_returns_400(client, auth_headers):
    response = client.get("/api/v1/orders", params={"status": "unknown"}, headers=auth_headers)
    assert response.status_code == 400


def test_list_orders_requires_auth(client):
    response = client.get("/api/v1/orders")
    assert response.status_code in (401, 403)


# ============================================================
# PATCH /orders/{order_id} — смена статуса
# ============================================================


def test_patch_order_cancel_does_not_accrue(
    client, auth_headers, auth_user, make_shift, make_order, db_session
):
    shift = make_shift(auth_user.id, status="active")
    order = make_order(
        auth_user.id,
        shift_id=shift.id,
        status="in_progress",
        total_income=1500.0,
        total_expenses=120.0,
        total_distance=6.0,
        start_at=datetime(2026, 1, 10, 9, 0),
        end_at=datetime(2026, 1, 10, 9, 30),
    )
    response = client.patch(
        f"/api/v1/orders/{order.id}",
        json={"status": "cancelled"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"

    db_session.expire_all()
    updated_shift = db_session.query(Shift).filter(Shift.id == shift.id).first()
    # Отмена: 0 дохода и 0 в счётчике...
    assert updated_shift.orders_count == 0
    assert updated_shift.total_income == 0.0
    # ...но фактические расходы/пробег/время остаются в смене
    assert updated_shift.total_expenses == 120.0
    assert updated_shift.net_profit == -120.0
    assert updated_shift.total_distance == 6.0
    assert updated_shift.total_order_time_seconds == 1800


def test_patch_order_completed_accrues_once_idempotently(
    client, auth_headers, auth_user, make_shift, make_order, db_session
):
    shift = make_shift(auth_user.id, status="active")
    order = make_order(
        auth_user.id,
        shift_id=shift.id,
        status="in_progress",
        total_income=800.0,
        total_expenses=100.0,
        net_profit=700.0,
        total_distance=4.0,
    )
    first = client.patch(
        f"/api/v1/orders/{order.id}", json={"status": "completed"}, headers=auth_headers
    )
    assert first.status_code == 200
    second = client.patch(
        f"/api/v1/orders/{order.id}", json={"status": "completed"}, headers=auth_headers
    )
    assert second.status_code == 200

    db_session.expire_all()
    updated_shift = db_session.query(Shift).filter(Shift.id == shift.id).first()
    assert updated_shift.orders_count == 1
    assert updated_shift.total_income == 800.0


def test_patch_order_invalid_transitions_return_400(client, auth_headers, auth_user, make_order):
    completed = make_order(auth_user.id, status="completed")
    cancelled = make_order(auth_user.id, status="cancelled")

    for order, new_status in (
        (completed, "in_progress"),
        (completed, "cancelled"),
        (cancelled, "completed"),
        (cancelled, "in_progress"),
    ):
        response = client.patch(
            f"/api/v1/orders/{order.id}",
            json={"status": new_status},
            headers=auth_headers,
        )
        assert response.status_code == 400


def test_patch_order_unknown_status_returns_400(client, auth_headers, auth_user, make_order):
    order = make_order(auth_user.id, status="in_progress")
    response = client.patch(
        f"/api/v1/orders/{order.id}", json={"status": "done"}, headers=auth_headers
    )
    assert response.status_code == 400
    missing = client.patch(f"/api/v1/orders/{order.id}", json={}, headers=auth_headers)
    assert missing.status_code == 400


def test_patch_order_other_user_returns_404(
    client, auth_headers, second_user_headers, auth_user, make_order
):
    order = make_order(auth_user.id, status="in_progress")
    response = client.patch(
        f"/api/v1/orders/{order.id}",
        json={"status": "cancelled"},
        headers=second_user_headers,
    )
    assert response.status_code == 404


def test_patch_order_not_found_returns_404(client, auth_headers):
    response = client.patch(
        "/api/v1/orders/999999", json={"status": "cancelled"}, headers=auth_headers
    )
    assert response.status_code == 404


# ============================================================
# ПОШАГОВОЕ СОХРАНЕНИЕ НЕЗАВЕРШЁННОГО ЗАКАЗА
# ============================================================


def test_in_progress_order_has_null_end_at(client, auth_headers, db_session):
    """in_progress: start_at заполнен, end_at = NULL (endAt из payload игнорируется)."""
    _active_shift_id(client, auth_headers)
    payload = _order_payload(
        clientUuid="99999999-1111-4222-8333-444444444444",
        status="in_progress",
        startAt="2026-01-10T09:00:00+00:00",
        endAt="2026-01-10T09:05:00+00:00",
        deliveries=[],
    )
    response = _create_order(client, auth_headers, payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "in_progress"
    assert data["startAt"] == "2026-01-10T09:00:00+00:00"
    assert data["endAt"] is None

    db_session.expire_all()
    order = db_session.query(Order).filter(Order.id == data["id"]).first()
    assert order.end_at is None


def test_upsert_in_progress_and_paused_keep_end_at_null(client, auth_headers):
    """Повторный upsert в in_progress/paused не заполняет end_at."""
    _active_shift_id(client, auth_headers)
    client_uuid = "99999999-1111-4222-8333-444444444444"
    first = _create_order(
        client,
        auth_headers,
        _order_payload(clientUuid=client_uuid, status="in_progress", deliveries=[]),
    )
    assert first.status_code == 200

    paused = _create_order(
        client,
        auth_headers,
        _order_payload(
            clientUuid=client_uuid,
            status="paused",
            endAt="2026-01-10T09:05:00+00:00",
            deliveries=[],
        ),
    )
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"
    assert paused.json()["endAt"] is None

    resumed = _create_order(
        client,
        auth_headers,
        _order_payload(clientUuid=client_uuid, status="in_progress", deliveries=[]),
    )
    assert resumed.status_code == 200
    assert resumed.json()["endAt"] is None


def test_upsert_completed_sets_end_at_from_payload_or_now(client, auth_headers):
    """completed: end_at из payload, иначе now."""
    _active_shift_id(client, auth_headers)
    client_uuid = "66666666-1111-4222-8333-444444444444"
    in_progress = _create_order(
        client,
        auth_headers,
        _order_payload(clientUuid=client_uuid, status="in_progress", deliveries=[]),
    )
    assert in_progress.status_code == 200
    done = _create_order(
        client,
        auth_headers,
        _order_payload(
            clientUuid=client_uuid,
            status="completed",
            endAt="2026-01-10T10:00:00+00:00",
            deliveries=[],
        ),
    )
    assert done.status_code == 200
    assert done.json()["endAt"] == "2026-01-10T10:00:00+00:00"

    # Без endAt завершение заполняет end_at текущим временем
    other_uuid = "66666666-2222-4222-8333-444444444444"
    other = _create_order(
        client,
        auth_headers,
        _order_payload(clientUuid=other_uuid, status="in_progress", deliveries=[]),
    )
    assert other.status_code == 200
    done_now = _create_order(
        client,
        auth_headers,
        _order_payload(clientUuid=other_uuid, status="completed", deliveries=[]),
    )
    assert done_now.status_code == 200
    assert done_now.json()["endAt"] is not None


def test_current_delivery_saved_and_updated_step_by_step(client, auth_headers):
    """Текущая доставка создаётся in_progress на старте и обновляется на шагах."""
    _active_shift_id(client, auth_headers)
    client_uuid = "77777777-1111-4222-8333-444444444444"
    start = _create_order(
        client,
        auth_headers,
        _order_payload(
            clientUuid=client_uuid,
            status="in_progress",
            startAt="2026-01-10T09:00:00+00:00",
            deliveries=[
                {
                    "number": 1,
                    "weight": 0.0,
                    "distanceToShop": 0.0,
                    "distanceToClient": 0.0,
                    "status": "in_progress",
                }
            ],
        ),
    )
    assert start.status_code == 200
    delivery = start.json()["deliveries"][0]
    assert delivery["number"] == 1
    assert delivery["status"] == "in_progress"
    assert delivery["endAt"] is None

    # Шаг «магазин»: distance_to_shop записан, weight не затирается
    step = _create_order(
        client,
        auth_headers,
        _order_payload(
            clientUuid=client_uuid,
            status="in_progress",
            deliveries=[{"number": 1, "distanceToShop": 4.2, "status": "in_progress"}],
        ),
    )
    assert step.status_code == 200
    delivery = step.json()["deliveries"][0]
    assert delivery["distanceToShop"] == 4.2
    assert delivery["weight"] == 0.0
    assert delivery["status"] == "in_progress"

    # Шаг «вес»: weight записан
    step = _create_order(
        client,
        auth_headers,
        _order_payload(
            clientUuid=client_uuid,
            status="in_progress",
            deliveries=[{"number": 1, "weight": 3.5, "status": "in_progress"}],
        ),
    )
    assert step.json()["deliveries"][0]["weight"] == 3.5

    # Шаг «к клиенту»: distance_to_client + total_distance = d2shop + d2client
    step = _create_order(
        client,
        auth_headers,
        _order_payload(
            clientUuid=client_uuid,
            status="in_progress",
            deliveries=[{"number": 1, "distanceToClient": 2.5, "status": "in_progress"}],
        ),
    )
    body = step.json()
    assert body["deliveries"][0]["distanceToClient"] == 2.5
    assert body["totalDistance"] == 6.7

    # Доставка без status в payload — статус не меняется
    step = _create_order(
        client,
        auth_headers,
        _order_payload(
            clientUuid=client_uuid,
            status="in_progress",
            deliveries=[{"number": 1, "tip": 50.0}],
        ),
    )
    assert step.json()["deliveries"][0]["status"] == "in_progress"


def test_total_distance_formula_uses_first_shop_distance_only(client, auth_headers):
    """total_distance = distance_to_shop первой + sum(distance_to_client) всех."""
    _active_shift_id(client, auth_headers)
    payload = _order_payload(
        clientUuid="88888888-1111-4222-8333-444444444444",
        status="in_progress",
        totalDistance=999.0,
        deliveries=[
            {"number": 1, "distanceToShop": 2.0, "distanceToClient": 3.0, "status": "completed"},
            {"number": 2, "distanceToShop": 99.0, "distanceToClient": 1.5, "status": "in_progress"},
        ],
    )
    response = _create_order(client, auth_headers, payload)
    assert response.status_code == 200
    assert response.json()["totalDistance"] == 6.5  # 2.0 + 3.0 + 1.5


def test_total_distance_falls_back_to_payload_without_deliveries(client, auth_headers):
    _active_shift_id(client, auth_headers)
    response = _create_order(client, auth_headers, _order_payload(deliveries=[], totalDistance=7.7))
    assert response.status_code == 200
    assert response.json()["totalDistance"] == 7.7


def test_patch_order_cancel_sets_end_at_and_cancels_deliveries(
    client, auth_headers, auth_user, make_shift, make_order, make_delivery
):
    shift = make_shift(auth_user.id, status="active")
    order = make_order(
        auth_user.id,
        shift_id=shift.id,
        status="in_progress",
        start_at=datetime(2026, 12, 22, 9, 0),
        end_at=None,
    )
    make_delivery(order.id, number=1, status="in_progress")

    response = client.patch(
        f"/api/v1/orders/{order.id}", json={"status": "cancelled"}, headers=auth_headers
    )
    assert response.status_code == 200
    body = response.json()
    assert body["endAt"] is not None
    delivery = body["deliveries"][0]
    assert delivery["status"] == "cancelled"
    assert delivery["endAt"] is not None


def test_patch_order_completed_does_not_overwrite_existing_end_at(
    client, auth_headers, auth_user, make_shift, make_order
):
    shift = make_shift(auth_user.id, status="active")
    order = make_order(
        auth_user.id,
        shift_id=shift.id,
        status="in_progress",
        end_at=datetime(2026, 1, 10, 9, 30),
    )
    response = client.patch(
        f"/api/v1/orders/{order.id}", json={"status": "completed"}, headers=auth_headers
    )
    assert response.status_code == 200
    assert response.json()["endAt"] == "2026-01-10T09:30:00+00:00"


# ============================================================
# ЕДИНОЕ ВРЕМЯ: сериализация UTC с offset
# ============================================================


def test_iso_utc_serialization():
    """Naive в БД трактуется как UTC, aware приводится к UTC (всегда +00:00)."""
    assert _iso_utc(None) is None
    assert _iso_utc(datetime(2026, 1, 10, 9, 0)) == "2026-01-10T09:00:00+00:00"
    msk = datetime(2026, 1, 10, 12, 0, tzinfo=timezone(timedelta(hours=3)))
    assert _iso_utc(msk) == "2026-01-10T09:00:00+00:00"


# ============================================================
# _parse_dt: ISO, datetime и epoch (секунды/миллисекунды)
# ============================================================


def test_parse_dt_epoch_milliseconds():
    """Epoch в миллисекундах → naive UTC (1797993176637 = 2026-12-23 02:32:56.637)."""
    assert _parse_dt(1797993176637) == datetime(2026, 12, 23, 2, 32, 56, 637000)


def test_parse_dt_epoch_seconds_int_and_float():
    assert _parse_dt(1797993176) == datetime(2026, 12, 23, 2, 32, 56)
    assert _parse_dt(1797993176.5) == datetime(2026, 12, 23, 2, 32, 56, 500000)


def test_parse_dt_epoch_as_string():
    assert _parse_dt("1797993176637") == datetime(2026, 12, 23, 2, 32, 56, 637000)
    assert _parse_dt("1797993176.5") == datetime(2026, 12, 23, 2, 32, 56, 500000)


def test_parse_dt_iso_behaviour_unchanged():
    """ISO-строки и datetime парсятся как раньше (naive UTC на выходе)."""
    assert _parse_dt("2026-01-10T09:00:00Z") == datetime(2026, 1, 10, 9, 0)
    assert _parse_dt("2026-01-10T12:00:00+03:00") == datetime(2026, 1, 10, 9, 0)
    assert _parse_dt("2026-01-10T09:00:00") == datetime(2026, 1, 10, 9, 0)
    assert _parse_dt(datetime(2026, 1, 10, 9, 0)) == datetime(2026, 1, 10, 9, 0)
    aware = datetime(2026, 1, 10, 12, 0, tzinfo=timezone(timedelta(hours=3)))
    assert _parse_dt(aware) == datetime(2026, 1, 10, 9, 0)


def test_parse_dt_invalid_returns_none():
    assert _parse_dt(None) is None
    assert _parse_dt("") is None
    assert _parse_dt(True) is None
    assert _parse_dt(False) is None
    assert _parse_dt("abc") is None
    assert _parse_dt("nan") is None
    assert _parse_dt(1e30) is None


def test_create_order_accepts_epoch_start_at(client, auth_headers, auth_user, db_session):
    """POST /orders с startAt числом (epoch мс) сохраняет клиентское время, а не «сервер-сейчас»."""
    _active_shift_id(client, auth_headers)
    payload = _order_payload(
        clientUuid="22222222-3333-4444-8555-666666666666", status="in_progress"
    )
    payload["startAt"] = 1797993176637
    response = _create_order(client, auth_headers, payload)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["startAt"] == "2026-12-23T02:32:56.637000+00:00"
    assert data["endAt"] is None

    db_session.expire_all()
    order = db_session.query(Order).filter(Order.id == data["id"]).first()
    assert order.start_at == datetime(2026, 12, 23, 2, 32, 56, 637000)
    assert order.end_at is None
    assert order.status == "in_progress"
