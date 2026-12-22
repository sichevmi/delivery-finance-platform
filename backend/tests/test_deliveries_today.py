from datetime import datetime, timedelta

# ============================================================
# GET /api/v1/sync/today
# ============================================================


def test_today_requires_auth(client):
    response = client.get("/api/v1/sync/today")
    assert response.status_code in (401, 403)


def test_today_empty_data(client, auth_headers):
    response = client.get("/api/v1/sync/today", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data == {
        "status": "success",
        "date": datetime.utcnow().date().isoformat(),
        "shifts": [],
        "orders": [],
    }


def test_today_returns_shifts_and_orders_with_deliveries(
    client,
    auth_headers,
    auth_user,
    second_user,
    make_shift,
    make_order,
    make_delivery,
):
    now = datetime.utcnow()
    shift = make_shift(
        auth_user.id,
        status="active",
        created_at=now,
        duration_seconds=3600,
        total_order_time_seconds=0,
        total_paid_distance=12.5,
        total_idle_distance=3.5,
        orders_count=1,
        total_income=1500.0,
        total_expenses=400.0,
        net_profit=1100.0,
        start_time=now.isoformat(),
    )
    order = make_order(
        auth_user.id,
        shift_id=shift.id,
        created_at=now,
        service_name="Яндекс Еда",
        coefficient=1.5,
        delivery_number=7,
        total_paid_distance=12.5,
        total_income=1500.0,
        total_expenses=400.0,
        net_profit=1100.0,
        total_time_seconds=3600,
        shop_address="ул. Складская, 5",
        status="active",
    )
    make_delivery(
        order.id,
        number=1,
        weight=3.5,
        time_to_shop=60,
        distance_to_shop=1.5,
        time_receiving=30,
        time_to_client=180,
        distance_to_client=2.5,
        paid_distance_to_client=11.0,
        time_delivery=30,
        tip=0.0,
        status="active",
    )

    # Прошлая смена (completed, вчера) — не попадает в сегодняшние данные
    make_shift(
        auth_user.id,
        status="completed",
        created_at=now - timedelta(days=1),
        total_income=9999.0,
    )
    # Чужая сегодняшняя смена — не попадает
    make_shift(second_user.id, status="active", created_at=now, total_income=7777.0)

    response = client.get("/api/v1/sync/today", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["date"] == now.date().isoformat()

    assert len(data["shifts"]) == 1
    s = data["shifts"][0]
    assert s["id"] == shift.id
    assert s["status"] == "active"
    assert s["durationSeconds"] == 3600
    assert s["totalPaidDistance"] == 12.5
    assert s["totalIdleDistance"] == 3.5
    assert s["ordersCount"] == 1
    assert s["totalIncome"] == 1500.0
    assert s["totalExpenses"] == 400.0
    assert s["netProfit"] == 1100.0
    # order_time считается по доставкам: 60+30 + 180+30 = 300
    assert s["totalOrderTimeSeconds"] == 300
    assert s["totalIdleTimeSeconds"] == 3300

    assert len(data["orders"]) == 1
    o = data["orders"][0]
    assert o["id"] == order.id
    assert o["shiftId"] == shift.id
    assert o["serviceName"] == "Яндекс Еда"
    assert o["coefficient"] == 1.5
    assert o["deliveryNumber"] == 7
    assert o["totalPaidDistance"] == 12.5
    assert o["totalIncome"] == 1500.0
    assert o["totalExpenses"] == 400.0
    assert o["netProfit"] == 1100.0
    assert o["totalTimeSeconds"] == 3600
    assert o["shopAddress"] == "ул. Складская, 5"
    assert o["status"] == "active"
    assert o["createdAt"] == now.isoformat()

    assert len(o["deliveries"]) == 1
    d = o["deliveries"][0]
    assert d["number"] == 1
    assert d["weight"] == 3.5
    assert d["timeToShop"] == 60
    assert d["distanceToShop"] == 1.5
    assert d["timeReceiving"] == 30
    assert d["timeToClient"] == 180
    assert d["distanceToClient"] == 2.5
    assert d["paidDistanceToClient"] == 11.0
    assert d["timeDelivery"] == 30
    assert d["tip"] == 0.0
    assert d["status"] == "active"


def test_today_tip_defaults_to_zero_when_none(
    client, auth_headers, auth_user, make_shift, make_order, make_delivery
):
    now = datetime.utcnow()
    shift = make_shift(auth_user.id, status="active", created_at=now)
    order = make_order(auth_user.id, shift_id=shift.id, created_at=now)
    make_delivery(order.id, tip=None)

    response = client.get("/api/v1/sync/today", headers=auth_headers)
    assert response.status_code == 200
    delivery = response.json()["orders"][0]["deliveries"][0]
    assert delivery["tip"] == 0.0


def test_today_idle_time_uses_saved_order_time_when_present(
    client, auth_headers, auth_user, make_shift
):
    now = datetime.utcnow()
    make_shift(
        auth_user.id,
        status="active",
        created_at=now,
        duration_seconds=1000,
        total_order_time_seconds=600,
    )

    response = client.get("/api/v1/sync/today", headers=auth_headers)
    assert response.status_code == 200
    shift = response.json()["shifts"][0]
    assert shift["totalOrderTimeSeconds"] == 600
    assert shift["totalIdleTimeSeconds"] == 400


def test_today_idle_time_never_negative(client, auth_headers, auth_user, make_shift):
    now = datetime.utcnow()
    make_shift(
        auth_user.id,
        status="active",
        created_at=now,
        duration_seconds=100,
        total_order_time_seconds=600,
    )

    response = client.get("/api/v1/sync/today", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["shifts"][0]["totalIdleTimeSeconds"] == 0


def test_today_returns_start_end_at_and_computed_total_time(
    client, auth_headers, auth_user, make_shift, make_order, make_delivery
):
    now = datetime.utcnow()
    shift = make_shift(auth_user.id, status="active", created_at=now)
    order = make_order(
        auth_user.id,
        shift_id=shift.id,
        created_at=now,
        start_at=datetime(2026, 1, 10, 9, 0),
        end_at=datetime(2026, 1, 10, 9, 30),
        total_time_seconds=0,
    )
    make_delivery(
        order.id,
        start_at=datetime(2026, 1, 10, 9, 5),
        end_at=datetime(2026, 1, 10, 9, 25),
    )

    response = client.get("/api/v1/sync/today", headers=auth_headers)
    assert response.status_code == 200
    o = response.json()["orders"][0]
    assert o["startAt"] == "2026-01-10T09:00:00"
    assert o["endAt"] == "2026-01-10T09:30:00"
    # Длительность берётся из end_at - start_at, а не из total_time_seconds
    assert o["totalTimeSeconds"] == 1800
    d = o["deliveries"][0]
    assert d["startAt"] == "2026-01-10T09:05:00"
    assert d["endAt"] == "2026-01-10T09:25:00"
