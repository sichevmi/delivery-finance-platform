import asyncio
from datetime import datetime

from app.modules.deliveries.models import Delivery, Order, Shift
from app.modules.deliveries.services import DeliveryService

# ============================================================
# DeliveryService.sync_shifts
# ============================================================


def test_sync_shifts_creates_shift(db_session):
    service = DeliveryService(db_session)
    result = asyncio.run(
        service.sync_shifts(
            [
                {
                    "localId": 101,
                    "startTime": "2025-03-15T08:00:00",
                    "endTime": "2025-03-15T16:00:00",
                    "durationSeconds": 28800,
                    "totalPaidDistance": 42.5,
                    "totalIdleDistance": 7.5,
                    "totalOrderTimeSeconds": 12000,
                    "ordersCount": 5,
                    "totalIncome": 3500.0,
                    "totalExpenses": 900.0,
                    "netProfit": 2600.0,
                    "status": "completed",
                }
            ],
            user_id=1,
        )
    )
    assert len(result) == 1
    assert result[0]["localId"] == 101
    server_id = result[0]["serverId"]
    assert server_id is not None

    shift = db_session.query(Shift).filter(Shift.id == server_id).first()
    assert shift is not None
    assert shift.local_id == 101
    assert shift.user_id == 1
    assert shift.start_time == "2025-03-15T08:00:00"
    assert shift.end_time == "2025-03-15T16:00:00"
    assert shift.duration_seconds == 28800
    assert shift.total_paid_distance == 42.5
    assert shift.total_idle_distance == 7.5
    assert shift.total_order_time_seconds == 12000
    assert shift.orders_count == 5
    assert shift.total_income == 3500.0
    assert shift.total_expenses == 900.0
    assert shift.net_profit == 2600.0
    assert shift.status == "completed"
    assert shift.is_synced is True
    assert shift.synced_at is not None


def test_sync_shifts_is_idempotent_by_local_id(db_session):
    """Повторная синхронизация обновляет ту же запись, а не создаёт дубль."""
    service = DeliveryService(db_session)
    first = asyncio.run(
        service.sync_shifts(
            [{"localId": 7, "durationSeconds": 100, "totalIncome": 10.0, "status": "active"}],
            user_id=1,
        )
    )
    server_id = first[0]["serverId"]

    second = asyncio.run(
        service.sync_shifts(
            [{"localId": 7, "durationSeconds": 200, "totalIncome": 25.0, "status": "completed"}],
            user_id=1,
        )
    )
    assert second[0]["serverId"] == server_id

    db_session.expire_all()
    shifts = db_session.query(Shift).filter(Shift.local_id == 7).all()
    assert len(shifts) == 1
    assert shifts[0].duration_seconds == 200
    assert shifts[0].total_income == 25.0
    assert shifts[0].status == "completed"


def test_sync_shifts_uses_default_status_and_zeros(db_session):
    service = DeliveryService(db_session)
    result = asyncio.run(service.sync_shifts([{"localId": 8}], user_id=2))
    shift = db_session.query(Shift).filter(Shift.id == result[0]["serverId"]).first()
    assert shift.status == "completed"
    assert shift.duration_seconds == 0
    assert shift.total_income == 0
    assert shift.orders_count == 0
    assert shift.local_id == 8
    assert shift.user_id == 2


def test_sync_shifts_same_local_id_different_users_are_separate(db_session):
    """local_id уникален в рамках пользователя."""
    service = DeliveryService(db_session)
    r1 = asyncio.run(service.sync_shifts([{"localId": 1, "totalIncome": 100.0}], user_id=1))
    r2 = asyncio.run(service.sync_shifts([{"localId": 1, "totalIncome": 200.0}], user_id=2))
    assert r1[0]["serverId"] != r2[0]["serverId"]
    assert db_session.query(Shift).count() == 2


# ============================================================
# DeliveryService.sync_orders / _sync_delivery
# ============================================================


def _order_payload(local_id=1, shift_local_id=10, **overrides):
    payload = {
        "localId": local_id,
        "shiftId": shift_local_id,
        "serviceName": "Яндекс Еда",
        "coefficient": 1.5,
        "deliveryNumber": 7,
        "totalPaidDistance": 12.5,
        "totalIncome": 1500.0,
        "totalExpenses": 400.0,
        "netProfit": 1100.0,
        "totalTimeSeconds": 3600,
        "deliveries": [
            {
                "localId": 501,
                "number": 1,
                "clientAddress": "ул. Клиентская, 10",
                "apartment": "42",
                "weight": 3.5,
                "timeToShop": 60,
                "distanceToShop": 1.5,
                "timeReceiving": 30,
                "timeToClient": 180,
                "distanceToClient": 2.5,
                "paidDistanceToClient": 7.5,
                "timeDelivery": 30,
            }
        ],
    }
    payload.update(overrides)
    return payload


def test_sync_orders_creates_order_and_deliveries(db_session):
    service = DeliveryService(db_session)
    asyncio.run(service.sync_shifts([{"localId": 10}], user_id=1))
    shift = db_session.query(Shift).filter(Shift.local_id == 10).first()

    result = asyncio.run(service.sync_orders([_order_payload()], user_id=1))
    assert len(result) == 1
    assert result[0]["localId"] == 1

    order = db_session.query(Order).filter(Order.id == result[0]["serverId"]).first()
    assert order is not None
    assert order.local_id == 1
    assert order.user_id == 1
    assert order.shift_id == shift.id
    assert order.service_name == "Яндекс Еда"
    assert order.coefficient == 1.5
    assert order.delivery_number == 7
    assert order.total_paid_distance == 12.5
    assert order.total_income == 1500.0
    assert order.total_expenses == 400.0
    assert order.net_profit == 1100.0
    assert order.total_time_seconds == 3600
    assert order.status == "completed"
    assert order.is_synced is True

    deliveries = db_session.query(Delivery).filter(Delivery.order_id == order.id).all()
    assert len(deliveries) == 1
    delivery = deliveries[0]
    assert delivery.local_id == 501
    assert delivery.number == 1
    assert delivery.client_address == "ул. Клиентская, 10"
    assert delivery.apartment == "42"
    assert delivery.weight == 3.5
    assert delivery.time_to_shop == 60
    assert delivery.distance_to_shop == 1.5
    assert delivery.time_receiving == 30
    assert delivery.time_to_client == 180
    assert delivery.distance_to_client == 2.5
    assert delivery.paid_distance_to_client == 7.5
    assert delivery.time_delivery == 30
    assert delivery.is_synced is True


def test_sync_orders_is_idempotent_for_order_and_delivery(db_session):
    service = DeliveryService(db_session)
    asyncio.run(service.sync_shifts([{"localId": 10}], user_id=1))
    first = asyncio.run(service.sync_orders([_order_payload()], user_id=1))
    order_id = first[0]["serverId"]

    updated = _order_payload(totalIncome=2000.0)
    updated["deliveries"][0]["timeDelivery"] = 45
    updated["deliveries"][0]["paidDistanceToClient"] = 11.0
    second = asyncio.run(service.sync_orders([updated], user_id=1))
    assert second[0]["serverId"] == order_id

    db_session.expire_all()
    orders = db_session.query(Order).filter(Order.local_id == 1).all()
    assert len(orders) == 1
    assert orders[0].total_income == 2000.0

    deliveries = db_session.query(Delivery).filter(Delivery.order_id == order_id).all()
    assert len(deliveries) == 1
    assert deliveries[0].time_delivery == 45
    assert deliveries[0].paid_distance_to_client == 11.0


def test_sync_orders_skips_order_with_unknown_shift(db_session):
    """Заказ без существующей смены пропускается и не создаётся."""
    service = DeliveryService(db_session)
    result = asyncio.run(
        service.sync_orders([_order_payload(local_id=1, shift_local_id=999)], user_id=1)
    )
    assert result == []
    assert db_session.query(Order).count() == 0


def test_sync_orders_uses_defaults(db_session):
    service = DeliveryService(db_session)
    asyncio.run(service.sync_shifts([{"localId": 10}], user_id=1))
    result = asyncio.run(service.sync_orders([{"localId": 2, "shiftId": 10}], user_id=1))
    order = db_session.query(Order).filter(Order.id == result[0]["serverId"]).first()
    assert order.service_name == "Заказ"
    assert order.coefficient == 1.0
    assert order.delivery_number == 1
    assert order.total_paid_distance == 0
    assert order.total_income == 0
    assert order.total_expenses == 0
    assert order.net_profit == 0
    assert order.total_time_seconds == 0
    assert order.status == "completed"


def test_sync_settings_returns_success(db_session):
    service = DeliveryService(db_session)
    result = asyncio.run(service.sync_settings({}, user_id=1))
    assert result["status"] == "success"
    assert result["version"] == 1
    # synced_at — валидная ISO-строка
    datetime.fromisoformat(result["synced_at"])
