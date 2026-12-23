from datetime import datetime
from types import SimpleNamespace

from app.modules.analytics.router import (
    MONTH_SHORT,
    _day_bounds,
    _month_bounds,
    _summary_from_shifts,
)

# ============================================================
# UNIT: чистые функции аналитики
# ============================================================


def test_month_bounds_regular_month():
    start, end = _month_bounds(2025, 3)
    assert start == datetime(2025, 3, 1)
    assert end == datetime(2025, 4, 1)


def test_month_bounds_december_rolls_to_next_year():
    start, end = _month_bounds(2025, 12)
    assert start == datetime(2025, 12, 1)
    assert end == datetime(2026, 1, 1)


def test_day_bounds_mid_month():
    start, end = _day_bounds(2025, 3, 15)
    assert start == datetime(2025, 3, 15)
    assert end == datetime(2025, 3, 16)


def test_day_bounds_last_day_of_february():
    start, end = _day_bounds(2024, 2, 29)
    assert start == datetime(2024, 2, 29)
    assert end == datetime(2024, 3, 1)


def test_day_bounds_last_day_of_december():
    start, end = _day_bounds(2025, 12, 31)
    assert start == datetime(2025, 12, 31)
    assert end == datetime(2026, 1, 1)


def test_summary_from_shifts_empty():
    assert _summary_from_shifts([]) == {
        "totalIncome": 0.0,
        "totalDistance": 0.0,
        "totalOrders": 0,
        "totalTimeSeconds": 0,
    }


def test_summary_from_shifts_aggregates_and_handles_none():
    shifts = [
        SimpleNamespace(
            total_income=1000.0,
            total_distance=10.0,
            total_idle_distance=5.0,
            orders_count=2,
            duration_seconds=3600,
        ),
        SimpleNamespace(
            total_income=500.55,
            total_distance=4.5,
            total_idle_distance=None,
            orders_count=None,
            duration_seconds=None,
        ),
    ]
    result = _summary_from_shifts(shifts)
    assert result == {
        "totalIncome": 1500.55,
        "totalDistance": 19.5,
        "totalOrders": 2,
        "totalTimeSeconds": 3600,
    }


# ============================================================
# API: GET /api/v1/analytics
# ============================================================


def test_analytics_requires_auth(client):
    response = client.get("/api/v1/analytics", params={"year": 2025})
    assert response.status_code in (401, 403)


def test_analytics_year_without_year_returns_422(client, auth_headers):
    response = client.get("/api/v1/analytics", headers=auth_headers)
    assert response.status_code == 422


def test_analytics_year_summary_and_buckets(
    client, auth_headers, auth_user, second_user, make_shift
):
    make_shift(
        auth_user.id,
        created_at=datetime(2025, 3, 15, 10, 0),
        total_income=1000.0,
        total_distance=10.0,
        total_idle_distance=5.0,
        orders_count=2,
        duration_seconds=3600,
    )
    make_shift(
        auth_user.id,
        created_at=datetime(2025, 3, 20, 10, 0),
        total_income=500.0,
        total_distance=4.0,
        total_idle_distance=1.0,
        orders_count=1,
        duration_seconds=1800,
    )
    make_shift(
        auth_user.id,
        created_at=datetime(2024, 12, 31, 23, 0),
        total_income=9999.0,
        orders_count=99,
    )
    # Чужая смена — не должна попадать в аналитику пользователя
    make_shift(
        second_user.id,
        created_at=datetime(2025, 3, 15, 10, 0),
        total_income=7777.0,
        orders_count=77,
    )

    response = client.get(
        "/api/v1/analytics",
        params={"year": 2025, "period": "year"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()

    assert data["summary"] == {
        "totalIncome": 1500.0,
        "totalDistance": 20.0,
        "totalOrders": 3,
        "totalTimeSeconds": 5400,
    }

    chart = data["chartPoints"]
    assert len(chart) == 12
    assert [p["label"] for p in chart] == MONTH_SHORT
    march = chart[2]
    assert march == {"label": "Мар", "value": 1500.0, "ordersCount": 3}
    assert chart[0] == {"label": "Янв", "value": 0.0, "ordersCount": 0}
    assert chart[11] == {"label": "Дек", "value": 0.0, "ordersCount": 0}

    tiles = data["periodTiles"]
    assert len(tiles) == 12
    assert tiles[2]["title"] == "Мар"
    assert tiles[2]["profit"] == 1500.0
    assert tiles[2]["ordersCount"] == 3
    assert tiles[2]["startDate"] == "2025-03-01T00:00:00"
    assert tiles[2]["endDate"] == "2025-04-01T00:00:00"
    assert tiles[11]["endDate"] == "2026-01-01T00:00:00"


def test_analytics_month_without_month_returns_400(client, auth_headers):
    response = client.get(
        "/api/v1/analytics",
        params={"year": 2025, "period": "month"},
        headers=auth_headers,
    )
    assert response.status_code == 400


def test_analytics_unknown_period_returns_400(client, auth_headers):
    response = client.get(
        "/api/v1/analytics",
        params={"year": 2025, "period": "week"},
        headers=auth_headers,
    )
    assert response.status_code == 400


def test_analytics_month_buckets_by_day(client, auth_headers, auth_user, make_shift):
    make_shift(
        auth_user.id,
        created_at=datetime(2025, 3, 15, 10, 0),
        total_income=1000.0,
        total_distance=10.0,
        total_idle_distance=5.0,
        orders_count=2,
        duration_seconds=3600,
    )
    make_shift(
        auth_user.id,
        created_at=datetime(2025, 3, 20, 10, 0),
        total_income=500.0,
        total_distance=4.0,
        total_idle_distance=1.0,
        orders_count=1,
        duration_seconds=1800,
    )
    # Другой месяц — не должен попасть в март
    make_shift(
        auth_user.id,
        created_at=datetime(2025, 4, 1, 0, 0),
        total_income=9999.0,
        orders_count=99,
    )

    response = client.get(
        "/api/v1/analytics",
        params={"year": 2025, "period": "month", "month": 3},
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()

    assert data["summary"] == {
        "totalIncome": 1500.0,
        "totalDistance": 20.0,
        "totalOrders": 3,
        "totalTimeSeconds": 5400,
    }

    chart = data["chartPoints"]
    assert len(chart) == 31
    assert chart[14] == {"label": "15", "value": 1000.0, "ordersCount": 2}
    assert chart[19] == {"label": "20", "value": 500.0, "ordersCount": 1}
    assert chart[0] == {"label": "1", "value": 0.0, "ordersCount": 0}

    tiles = data["periodTiles"]
    assert len(tiles) == 31
    assert tiles[14]["title"] == "15 Мар"
    assert tiles[14]["profit"] == 1000.0
    assert tiles[14]["startDate"] == "2025-03-15T00:00:00"
    assert tiles[14]["endDate"] == "2025-03-16T00:00:00"
    assert tiles[30]["title"] == "31 Мар"
    assert tiles[30]["endDate"] == "2025-04-01T00:00:00"


def test_analytics_day_without_day_returns_400(client, auth_headers):
    response = client.get(
        "/api/v1/analytics",
        params={"year": 2025, "period": "day", "month": 3},
        headers=auth_headers,
    )
    assert response.status_code == 400


def test_analytics_day_tiles_are_orders(
    client, auth_headers, auth_user, second_user, make_shift, make_order, make_delivery
):
    make_shift(
        auth_user.id,
        created_at=datetime(2025, 3, 15, 8, 0),
        total_income=1000.0,
        total_distance=10.0,
        total_idle_distance=5.0,
        orders_count=2,
        duration_seconds=3600,
    )
    order1 = make_order(
        auth_user.id,
        start_at=datetime(2025, 3, 15, 9, 0),
        service_name="Самокат",
        total_income=400.0,
    )
    make_delivery(order1.id, number=1)
    make_delivery(order1.id, number=2)
    order2 = make_order(
        auth_user.id,
        start_at=datetime(2025, 3, 15, 12, 0),
        service_name="Купер",
        total_income=600.123,
    )
    # Заказ другого дня, заказ другого пользователя — не попадают
    make_order(auth_user.id, start_at=datetime(2025, 3, 14, 23, 59), total_income=111.0)
    make_order(second_user.id, start_at=datetime(2025, 3, 15, 10, 0), total_income=222.0)

    response = client.get(
        "/api/v1/analytics",
        params={"year": 2025, "period": "day", "month": 3, "day": 15},
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()

    assert data["chartPoints"] == []
    assert data["summary"] == {
        "totalIncome": 1000.0,
        "totalDistance": 15.0,
        "totalOrders": 2,
        "totalTimeSeconds": 3600,
    }

    tiles = data["periodTiles"]
    assert len(tiles) == 2
    # Сортировка по startAt desc
    assert tiles[0]["orderId"] == order2.id
    assert tiles[0]["serviceName"] == "Купер"
    assert tiles[0]["profit"] == 600.12
    assert tiles[0]["deliveriesCount"] == 0
    assert tiles[0]["startDate"] == "2025-03-15T12:00:00+00:00"
    assert tiles[0]["endDate"] == "2025-03-15T12:00:00+00:00"

    assert tiles[1]["orderId"] == order1.id
    assert tiles[1]["serviceName"] == "Самокат"
    assert tiles[1]["profit"] == 400.0
    assert tiles[1]["deliveriesCount"] == 2


def test_analytics_day_excludes_unfinished_orders(client, auth_headers, auth_user, make_order):
    make_order(
        auth_user.id,
        status="in_progress",
        start_at=datetime(2025, 3, 15, 10, 0),
        total_income=500.0,
    )
    make_order(
        auth_user.id,
        status="paused",
        start_at=datetime(2025, 3, 15, 11, 0),
        total_income=600.0,
    )
    # Отменённый заказ тоже не попадает в плитки (виден в GET /orders?status=cancelled)
    make_order(
        auth_user.id,
        status="cancelled",
        start_at=datetime(2025, 3, 15, 11, 30),
        total_income=0.0,
    )
    completed = make_order(
        auth_user.id,
        status="completed",
        start_at=datetime(2025, 3, 15, 12, 0),
        total_income=700.0,
    )

    response = client.get(
        "/api/v1/analytics",
        params={"year": 2025, "period": "day", "month": 3, "day": 15},
        headers=auth_headers,
    )
    assert response.status_code == 200
    tiles = response.json()["periodTiles"]
    assert [t["orderId"] for t in tiles] == [completed.id]


def test_analytics_day_tiles_match_shift_orders_count(
    client, auth_headers, auth_user, make_shift, make_order
):
    """Плитки дня (completed) совпадают с orders_count смены (completed)."""
    make_shift(
        auth_user.id,
        created_at=datetime(2025, 3, 15, 8, 0),
        orders_count=2,
        total_income=1200.0,
        total_distance=15.0,
        duration_seconds=3600,
    )
    for i in range(2):
        make_order(
            auth_user.id,
            status="completed",
            start_at=datetime(2025, 3, 15, 9 + i, 0),
            total_income=600.0,
        )
    make_order(
        auth_user.id,
        status="cancelled",
        start_at=datetime(2025, 3, 15, 11, 0),
        total_income=0.0,
    )

    response = client.get(
        "/api/v1/analytics",
        params={"year": 2025, "period": "day", "month": 3, "day": 15},
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["summary"]["totalOrders"] == 2
    assert len(data["periodTiles"]) == 2


# ============================================================
# API: GET /api/v1/analytics/order/{order_id}
# ============================================================


def test_order_details_returns_order_and_deliveries(
    client, auth_headers, auth_user, make_order, make_delivery
):
    order = make_order(
        auth_user.id,
        service_name="Яндекс Еда",
        coefficient=1.5,
        delivery_number=7,
        total_distance=12.5,
        total_income=1500.0,
        total_expenses=400.0,
        net_profit=1100.0,
        shop_address="ул. Складская, 5",
        status="active",
        start_at=datetime(2025, 3, 15, 9, 0),
        end_at=datetime(2025, 3, 15, 10, 0),
    )
    make_delivery(
        order.id,
        number=1,
        weight=3.5,
        distance_to_shop=1.5,
        distance_to_client=2.5,
        paid_distance_no_bypass=11.0,
        tip=100.0,
        status="completed",
    )

    response = client.get(f"/api/v1/analytics/order/{order.id}", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == order.id
    assert data["shiftId"] is None
    assert data["serviceName"] == "Яндекс Еда"
    assert data["coefficient"] == 1.5
    assert data["deliveryNumber"] == 7
    assert data["totalDistance"] == 12.5
    assert data["totalIncome"] == 1500.0
    assert data["totalExpenses"] == 400.0
    assert data["netProfit"] == 1100.0
    assert data["totalTimeSeconds"] == 3600
    assert data["shopAddress"] == "ул. Складская, 5"
    assert data["status"] == "active"
    assert data["startAt"] == "2025-03-15T09:00:00+00:00"
    assert data["endAt"] == "2025-03-15T10:00:00+00:00"
    assert "createdAt" not in data

    assert len(data["deliveries"]) == 1
    delivery = data["deliveries"][0]
    assert delivery["number"] == 1
    assert delivery["weight"] == 3.5
    assert delivery["distanceToShop"] == 1.5
    assert delivery["distanceToClient"] == 2.5
    assert delivery["paidDistanceNoBypass"] == 11.0
    assert delivery["tip"] == 100.0
    assert delivery["status"] == "completed"
    assert "timeToShop" not in delivery
    assert "timeReceiving" not in delivery
    assert "timeToClient" not in delivery
    assert "timeDelivery" not in delivery


def test_order_details_not_found_returns_404(client, auth_headers):
    response = client.get("/api/v1/analytics/order/999999", headers=auth_headers)
    assert response.status_code == 404


def test_order_details_other_user_returns_404(client, second_user_headers, auth_user, make_order):
    order = make_order(auth_user.id, total_income=500.0)
    response = client.get(f"/api/v1/analytics/order/{order.id}", headers=second_user_headers)
    assert response.status_code == 404


def test_order_details_requires_auth(client, auth_user, make_order):
    order = make_order(auth_user.id)
    response = client.get(f"/api/v1/analytics/order/{order.id}")
    assert response.status_code in (401, 403)


def test_order_details_uses_start_end_at_for_total_time(
    client, auth_headers, auth_user, make_order, make_delivery
):
    order = make_order(
        auth_user.id,
        status="completed",
        start_at=datetime(2026, 1, 10, 9, 0),
        end_at=datetime(2026, 1, 10, 9, 45),
    )
    make_delivery(
        order.id,
        start_at=datetime(2026, 1, 10, 9, 10),
        end_at=datetime(2026, 1, 10, 9, 40),
    )

    response = client.get(f"/api/v1/analytics/order/{order.id}", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["startAt"] == "2026-01-10T09:00:00+00:00"
    assert data["endAt"] == "2026-01-10T09:45:00+00:00"
    assert data["totalTimeSeconds"] == 2700
    delivery = data["deliveries"][0]
    assert delivery["startAt"] == "2026-01-10T09:10:00+00:00"
    assert delivery["endAt"] == "2026-01-10T09:40:00+00:00"


# ============================================================
# ЕДИНОЕ ВРЕМЯ: границы дня/месяца по смещению устройства
# ============================================================


def test_local_day_range_utc_offset_shifts_boundaries():
    """При offset=+180 (MSK) 10 января локально = [9 янв 21:00 UTC, 10 янв 21:00 UTC)."""
    from app.modules.analytics.router import _local_day_range_utc

    start, end = _local_day_range_utc(2026, 1, 10, 180)
    assert start == datetime(2026, 1, 9, 21, 0)
    assert end == datetime(2026, 1, 10, 21, 0)

    start, end = _local_day_range_utc(2026, 1, 10, 0)
    assert start == datetime(2026, 1, 10, 0, 0)
    assert end == datetime(2026, 1, 11, 0, 0)


def test_analytics_day_respects_utc_offset(client, auth_headers, auth_user, make_order):
    """Заказ 22:30 UTC 9 янв = 01:30 MSK 10 янв: при offset=180 — в дне 10-го."""
    order = make_order(
        auth_user.id,
        status="completed",
        start_at=datetime(2026, 1, 9, 22, 30),
        total_income=500.0,
    )

    response = client.get(
        "/api/v1/analytics",
        params={
            "year": 2026,
            "period": "day",
            "month": 1,
            "day": 10,
            "utcOffsetMinutes": 180,
        },
        headers=auth_headers,
    )
    assert response.status_code == 200
    tiles = response.json()["periodTiles"]
    assert [t["orderId"] for t in tiles] == [order.id]
    assert tiles[0]["startDate"] == "2026-01-09T22:30:00+00:00"

    # Без смещения (UTC) тот же заказ относится к 9 января
    response = client.get(
        "/api/v1/analytics",
        params={"year": 2026, "period": "day", "month": 1, "day": 10},
        headers=auth_headers,
    )
    assert response.json()["periodTiles"] == []

    response = client.get(
        "/api/v1/analytics",
        params={"year": 2026, "period": "day", "month": 1, "day": 9},
        headers=auth_headers,
    )
    assert [t["orderId"] for t in response.json()["periodTiles"]] == [order.id]
