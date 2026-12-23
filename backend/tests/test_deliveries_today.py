from datetime import date, datetime, timedelta

from app.modules.deliveries.router import _local_day_range_utc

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
        total_distance=12.5,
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
        start_at=now - timedelta(seconds=3600),
        end_at=now,
        service_name="Яндекс Еда",
        coefficient=1.5,
        delivery_number=7,
        total_distance=12.5,
        total_income=1500.0,
        total_expenses=400.0,
        net_profit=1100.0,
        shop_address="ул. Складская, 5",
        status="completed",
    )
    make_delivery(
        order.id,
        number=1,
        weight=3.5,
        distance_to_shop=1.5,
        distance_to_client=2.5,
        paid_distance_no_bypass=11.0,
        tip=0.0,
        status="completed",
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
    assert s["totalDistance"] == 12.5
    assert s["totalIdleDistance"] == 3.5
    assert s["ordersCount"] == 1
    assert s["totalIncome"] == 1500.0
    assert s["totalExpenses"] == 400.0
    assert s["netProfit"] == 1100.0
    # order_time считается по заказам смены: end_at - start_at = 3600
    assert s["totalOrderTimeSeconds"] == 3600
    assert s["totalIdleTimeSeconds"] == 0

    assert len(data["orders"]) == 1
    o = data["orders"][0]
    assert o["id"] == order.id
    assert o["shiftId"] == shift.id
    assert o["serviceName"] == "Яндекс Еда"
    assert o["coefficient"] == 1.5
    assert o["deliveryNumber"] == 7
    assert o["totalDistance"] == 12.5
    assert o["totalIncome"] == 1500.0
    assert o["totalExpenses"] == 400.0
    assert o["netProfit"] == 1100.0
    assert o["totalTimeSeconds"] == 3600
    assert o["shopAddress"] == "ул. Складская, 5"
    assert o["status"] == "completed"
    assert o["clientUuid"] is None
    # Legacy-поля удалены из ответа
    assert "createdAt" not in o

    assert len(o["deliveries"]) == 1
    d = o["deliveries"][0]
    assert d["number"] == 1
    assert d["weight"] == 3.5
    assert d["distanceToShop"] == 1.5
    assert d["distanceToClient"] == 2.5
    assert d["paidDistanceNoBypass"] == 11.0
    assert d["tip"] == 0.0
    assert d["status"] == "completed"
    assert "timeToShop" not in d
    assert "timeReceiving" not in d
    assert "timeToClient" not in d
    assert "timeDelivery" not in d


def test_today_tip_defaults_to_zero_when_none(
    client, auth_headers, auth_user, make_shift, make_order, make_delivery
):
    now = datetime.utcnow()
    shift = make_shift(auth_user.id, status="active", created_at=now)
    order = make_order(auth_user.id, shift_id=shift.id)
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
        start_at=datetime(2026, 1, 10, 9, 0),
        end_at=datetime(2026, 1, 10, 9, 30),
    )
    make_delivery(
        order.id,
        start_at=datetime(2026, 1, 10, 9, 5),
        end_at=datetime(2026, 1, 10, 9, 25),
    )

    response = client.get("/api/v1/sync/today", headers=auth_headers)
    assert response.status_code == 200
    o = response.json()["orders"][0]
    assert o["startAt"] == "2026-01-10T09:00:00+00:00"
    assert o["endAt"] == "2026-01-10T09:30:00+00:00"
    # Длительность берётся из end_at - start_at
    assert o["totalTimeSeconds"] == 1800
    d = o["deliveries"][0]
    assert d["startAt"] == "2026-01-10T09:05:00+00:00"
    assert d["endAt"] == "2026-01-10T09:25:00+00:00"


def test_today_excludes_unfinished_orders(client, auth_headers, auth_user, make_shift, make_order):
    """in_progress/paused заказы не отдаются в /sync/today (только история)."""
    now = datetime.utcnow()
    shift = make_shift(auth_user.id, status="active", created_at=now)
    make_order(auth_user.id, shift_id=shift.id, status="in_progress", start_at=now)
    make_order(auth_user.id, shift_id=shift.id, status="paused", start_at=now)
    completed = make_order(auth_user.id, shift_id=shift.id, status="completed", start_at=now)

    response = client.get("/api/v1/sync/today", headers=auth_headers)
    assert response.status_code == 200
    orders = response.json()["orders"]
    assert [o["id"] for o in orders] == [completed.id]


def test_today_order_time_fallback_excludes_unfinished(
    client, auth_headers, auth_user, make_shift, make_order
):
    """Fallback totalOrderTimeSeconds суммирует только завершённые заказы смены."""
    now = datetime.utcnow()
    shift = make_shift(
        auth_user.id,
        status="active",
        created_at=now,
        duration_seconds=3600,
        total_order_time_seconds=0,
    )
    make_order(
        auth_user.id,
        shift_id=shift.id,
        status="in_progress",
        start_at=now - timedelta(seconds=1800),
        end_at=now,
    )
    make_order(
        auth_user.id,
        shift_id=shift.id,
        status="completed",
        start_at=now - timedelta(seconds=600),
        end_at=now,
    )

    response = client.get("/api/v1/sync/today", headers=auth_headers)
    assert response.status_code == 200
    shift_data = response.json()["shifts"][0]
    assert shift_data["totalOrderTimeSeconds"] == 600


# ============================================================
# ЕДИНОЕ ВРЕМЯ: naive UTC в БД, локальный день по utcOffsetMinutes
# ============================================================


def test_local_day_range_utc_msk_early_morning():
    """00:30 MSK 10 января = 21:30 UTC 9 января — относится к локальному дню 10-го."""
    now_utc = datetime(2026, 1, 9, 22, 30)
    today, start, end = _local_day_range_utc(now_utc, 180)
    assert today == date(2026, 1, 10)
    assert start == datetime(2026, 1, 9, 21, 0)
    assert end == datetime(2026, 1, 10, 21, 0)
    assert start <= now_utc < end


def test_local_day_range_utc_default_offset_zero():
    now_utc = datetime(2026, 1, 9, 22, 30)
    today, start, end = _local_day_range_utc(now_utc, 0)
    assert today == date(2026, 1, 9)
    assert start == datetime(2026, 1, 9, 0, 0)
    assert end == datetime(2026, 1, 10, 0, 0)


def test_today_date_respects_utc_offset_minutes(client, auth_headers):
    """Поле date в /sync/today — локальная дата устройства по его смещению."""
    for offset in (-720, 0, 180, 720):
        expected = (datetime.utcnow() + timedelta(minutes=offset)).date().isoformat()
        response = client.get(
            "/api/v1/sync/today",
            params={"utcOffsetMinutes": offset},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.json()["date"] == expected


def test_today_rejects_too_large_utc_offset(client, auth_headers):
    response = client.get(
        "/api/v1/sync/today",
        params={"utcOffsetMinutes": 5000},
        headers=auth_headers,
    )
    assert response.status_code == 422
