from datetime import datetime, timedelta

from app.modules.deliveries.models import Settings, Shift

SHIFT_STATS = {
    "totalDistance": 12.5,
    "totalIdleDistance": 3.5,
    "totalOrderTimeSeconds": 1800,
    "ordersCount": 2,
    "totalIncome": 1500.0,
    "totalExpenses": 400.0,
    "netProfit": 1100.0,
    "durationSeconds": 3600,
}


def _start_shift(client, headers):
    response = client.post("/api/v1/shifts/start", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _activate_shift(client, headers):
    """start + resume: возвращает id активной смены."""
    shift = _start_shift(client, headers)
    response = client.post(f"/api/v1/shifts/{shift['id']}/resume", headers=headers)
    assert response.status_code == 200, response.text
    return shift["id"]


# ============================================================
# START
# ============================================================


def test_start_shift_creates_paused_shift(client, auth_headers, auth_user, db_session):
    """Первая смена создаётся в статусе paused с нулевыми счётчиками."""
    response = client.post("/api/v1/shifts/start", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["id"] is not None
    assert data["status"] == "paused"
    assert data["totalDistance"] == 0.0
    assert data["totalIdleDistance"] == 0.0
    assert data["ordersCount"] == 0
    assert data["durationSeconds"] == 0
    assert data["totalIncome"] == 0.0
    assert data["totalExpenses"] == 0.0
    assert data["netProfit"] == 0.0
    assert data["totalOrderTimeSeconds"] == 0

    db_session.expire_all()
    shift = db_session.query(Shift).filter(Shift.id == data["id"]).first()
    assert shift is not None
    assert shift.user_id == auth_user.id
    assert shift.status == "paused"


def test_start_shift_returns_existing_active_or_paused(client, auth_headers):
    """Повторный старт не создаёт дубль, а возвращает существующую смену."""
    first = _start_shift(client, auth_headers)
    second = _start_shift(client, auth_headers)
    assert second["id"] == first["id"]
    assert second["status"] == "paused"


def test_start_shift_closes_duplicate_shifts(
    client, auth_headers, auth_user, make_shift, db_session
):
    """Если в БД несколько активных/паузных смен — остаётся свежайшая, дубли закрываются."""
    now = datetime.utcnow()
    older = make_shift(auth_user.id, status="active", created_at=now - timedelta(hours=2))
    newest = make_shift(auth_user.id, status="paused", created_at=now - timedelta(minutes=1))

    response = client.post("/api/v1/shifts/start", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["id"] == newest.id

    db_session.expire_all()
    older_db = db_session.query(Shift).filter(Shift.id == older.id).first()
    newest_db = db_session.query(Shift).filter(Shift.id == newest.id).first()
    assert older_db.status == "completed"
    assert older_db.end_time is not None
    assert newest_db.status == "paused"


def test_start_shift_requires_auth(client):
    """Без токена смена не создаётся."""
    response = client.post("/api/v1/shifts/start")
    assert response.status_code in (401, 403)


# ============================================================
# STATE (промежуточное сохранение)
# ============================================================


def test_update_shift_state_applies_client_fields_only(client, auth_headers, db_session):
    """PATCH /state применяет только duration/idle; производные от заказов поля игнорирует."""
    shift = _start_shift(client, auth_headers)

    response = client.patch(
        f"/api/v1/shifts/{shift['id']}/state",
        json=SHIFT_STATS,
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["shift"]["id"] == shift["id"]
    assert data["shift"]["durationSeconds"] == 3600

    db_session.expire_all()
    db_shift = db_session.query(Shift).filter(Shift.id == shift["id"]).first()
    assert db_shift.duration_seconds == 3600
    assert db_shift.total_idle_distance == 3.5
    # Производные от заказов поля из payload не принимаются (заказов нет)
    assert db_shift.total_distance == 0.0
    assert db_shift.total_order_time_seconds == 0
    assert db_shift.orders_count == 0
    assert db_shift.total_income == 0.0
    assert db_shift.total_expenses == 0.0
    assert db_shift.net_profit == 0.0


def test_update_shift_state_partial_payload(client, auth_headers):
    """Передаём только часть полей — остальные не обнуляются."""
    shift = _start_shift(client, auth_headers)
    client.patch(
        f"/api/v1/shifts/{shift['id']}/state",
        json={"totalIncome": 500.0, "durationSeconds": 900},
        headers=auth_headers,
    )
    response = client.patch(
        f"/api/v1/shifts/{shift['id']}/state",
        json={"ordersCount": 1},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["shift"]["durationSeconds"] == 900


def test_update_shift_state_not_found_returns_404(client, auth_headers):
    """Несуществующая смена — 404 (не 500)."""
    response = client.patch(
        "/api/v1/shifts/999999/state",
        json={"durationSeconds": 1},
        headers=auth_headers,
    )
    assert response.status_code == 404


# ============================================================
# PAUSE / RESUME
# ============================================================


def test_pause_resume_flow(client, auth_headers, db_session):
    shift_id = _activate_shift(client, auth_headers)

    response = client.post(
        f"/api/v1/shifts/{shift_id}/pause",
        json={"durationSeconds": 1200, "totalIncome": 300.0},
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["shift"] == {"id": shift_id, "status": "paused", "durationSeconds": 1200}

    db_session.expire_all()
    db_shift = db_session.query(Shift).filter(Shift.id == shift_id).first()
    assert db_shift.status == "paused"
    assert db_shift.paused_at is not None
    assert db_shift.resumed_at is None
    # totalIncome из payload игнорируется — доход смены считается из заказов
    assert db_shift.total_income == 0.0

    response = client.post(
        f"/api/v1/shifts/{shift_id}/resume",
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "shift": {"id": shift_id, "status": "active"}}

    db_session.expire_all()
    db_shift = db_session.query(Shift).filter(Shift.id == shift_id).first()
    assert db_shift.status == "active"
    assert db_shift.paused_at is None
    assert db_shift.resumed_at is not None


def test_resume_active_shift_returns_400(client, auth_headers):
    """Нельзя возобновить уже активную смену — 400 (не 500)."""
    shift_id = _activate_shift(client, auth_headers)
    response = client.post(f"/api/v1/shifts/{shift_id}/resume", headers=auth_headers)
    assert response.status_code == 400


def test_pause_completed_shift_returns_400(client, auth_headers):
    """Нельзя приостановить завершённую смену — 400 (не 500)."""
    shift_id = _start_shift(client, auth_headers)["id"]
    client.post(f"/api/v1/shifts/{shift_id}/complete", json={}, headers=auth_headers)

    response = client.post(f"/api/v1/shifts/{shift_id}/pause", json={}, headers=auth_headers)
    assert response.status_code == 400


# ============================================================
# COMPLETE
# ============================================================


def test_complete_shift_saves_client_stats(client, auth_headers):
    """complete применяет duration/idle; производные от заказов — из пересчёта."""
    shift_id = _activate_shift(client, auth_headers)

    response = client.post(
        f"/api/v1/shifts/{shift_id}/complete",
        json=SHIFT_STATS,
        headers=auth_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    shift = body["shift"]
    assert shift["id"] == shift_id
    assert shift["status"] == "completed"
    assert shift["durationSeconds"] == 3600
    assert shift["totalIdleDistance"] == 3.5
    # Заказов нет — производные нулевые, payload их не задаёт
    assert shift["totalDistance"] == 0.0
    assert shift["totalOrderTimeSeconds"] == 0
    assert shift["ordersCount"] == 0
    assert shift["totalIncome"] == 0.0
    assert shift["totalExpenses"] == 0.0
    assert shift["netProfit"] == 0.0
    assert shift["pausedAt"] is None
    assert shift["resumedAt"] is None


def test_complete_shift_without_payload_keeps_client_stats(client, auth_headers):
    """Если клиентские поля не переданы — ранее сохранённые duration/idle не обнуляются."""
    shift_id = _activate_shift(client, auth_headers)
    client.patch(
        f"/api/v1/shifts/{shift_id}/state",
        json={"totalIncome": 900.0, "ordersCount": 3, "durationSeconds": 1800},
        headers=auth_headers,
    )

    response = client.post(
        f"/api/v1/shifts/{shift_id}/complete",
        json={},
        headers=auth_headers,
    )
    assert response.status_code == 200
    shift = response.json()["shift"]
    # duration сохранился; доход/счётчик из payload state не принимались
    assert shift["durationSeconds"] == 1800
    assert shift["totalIncome"] == 0.0
    assert shift["ordersCount"] == 0


def test_complete_shift_twice_returns_400(client, auth_headers):
    """Повторное завершение смены — 400 (не 500)."""
    shift_id = _activate_shift(client, auth_headers)
    first = client.post(f"/api/v1/shifts/{shift_id}/complete", json={}, headers=auth_headers)
    assert first.status_code == 200

    second = client.post(f"/api/v1/shifts/{shift_id}/complete", json={}, headers=auth_headers)
    assert second.status_code == 400


# ============================================================
# ПЕРЕСЧЁТ СМЕНЫ ИЗ ЗАКАЗОВ (единый источник истины)
# ============================================================


def test_shift_state_recalc_from_orders(
    client, auth_headers, auth_user, make_shift, make_order, db_session
):
    """PATCH /state пересчитывает доход/счётчик из completed; расходы/пробег/время — +cancelled."""
    shift = make_shift(auth_user.id, status="active")
    make_order(
        auth_user.id,
        shift_id=shift.id,
        status="completed",
        total_income=500.0,
        total_expenses=100.0,
        total_distance=10.0,
        start_at=datetime(2026, 1, 10, 9, 0),
        end_at=datetime(2026, 1, 10, 10, 0),
    )
    make_order(
        auth_user.id,
        shift_id=shift.id,
        status="completed",
        total_income=300.0,
        total_expenses=50.0,
        total_distance=5.0,
        start_at=datetime(2026, 1, 10, 11, 0),
        end_at=datetime(2026, 1, 10, 11, 30),
    )
    # Отменённый: 0 в доход и счётчик, но расходы/пробег/время остаются в смене
    make_order(
        auth_user.id,
        shift_id=shift.id,
        status="cancelled",
        total_income=999.0,
        total_expenses=20.0,
        total_distance=3.0,
        start_at=datetime(2026, 1, 10, 12, 0),
        end_at=datetime(2026, 1, 10, 12, 10),
    )
    # in_progress не учитывается вообще
    make_order(
        auth_user.id,
        shift_id=shift.id,
        status="in_progress",
        total_income=777.0,
        total_expenses=7.0,
        total_distance=7.0,
    )

    response = client.patch(
        f"/api/v1/shifts/{shift.id}/state",
        json=SHIFT_STATS,
        headers=auth_headers,
    )
    assert response.status_code == 200

    db_session.expire_all()
    updated = db_session.query(Shift).filter(Shift.id == shift.id).first()
    assert updated.orders_count == 2
    assert updated.total_income == 800.0
    # Settings в БД нет — idle-расход = 0
    assert updated.total_expenses == 170.0
    assert updated.net_profit == 630.0
    assert updated.total_distance == 18.0
    assert updated.total_order_time_seconds == 3600 + 1800 + 600
    # Клиентские поля применены
    assert updated.duration_seconds == 3600
    assert updated.total_idle_distance == 3.5


def test_shift_state_recalc_adds_idle_expense(
    client, auth_headers, auth_user, make_shift, make_order, db_session
):
    """Расходы смены = расходы заказов + total_idle_distance * cost_per_km (Settings)."""
    db_session.add(
        Settings(fuel_consumption=10.0, fuel_price=50.0, repair_cost=2.0, is_active=True)
    )
    db_session.commit()
    shift = make_shift(auth_user.id, status="active")
    make_order(
        auth_user.id,
        shift_id=shift.id,
        status="completed",
        total_income=1000.0,
        total_expenses=400.0,
        total_distance=20.0,
    )

    response = client.patch(
        f"/api/v1/shifts/{shift.id}/state",
        json={"durationSeconds": 1800, "totalIdleDistance": 3.5},
        headers=auth_headers,
    )
    assert response.status_code == 200

    db_session.expire_all()
    updated = db_session.query(Shift).filter(Shift.id == shift.id).first()
    # cost/km = 10/100*50 + 2 = 7.0; idle-расход = 3.5 * 7.0 = 24.5
    assert updated.total_expenses == 424.5
    assert updated.net_profit == 575.5


def test_complete_shift_recalcs_totals_from_orders(
    client, auth_headers, auth_user, make_shift, make_order
):
    """complete тоже пересчитывает производные поля; payload их не задаёт."""
    shift = make_shift(auth_user.id, status="active")
    make_order(
        auth_user.id,
        shift_id=shift.id,
        status="completed",
        total_income=700.0,
        total_expenses=200.0,
        total_distance=8.0,
    )

    response = client.post(
        f"/api/v1/shifts/{shift.id}/complete",
        json={"durationSeconds": 7200, "totalIncome": 9999.0, "ordersCount": 99},
        headers=auth_headers,
    )
    assert response.status_code == 200
    body = response.json()["shift"]
    assert body["ordersCount"] == 1
    assert body["totalIncome"] == 700.0
    assert body["totalExpenses"] == 200.0
    assert body["netProfit"] == 500.0
    assert body["totalDistance"] == 8.0
    assert body["durationSeconds"] == 7200


# ============================================================
# ИЗОЛЯЦИЯ ПО ПОЛЬЗОВАТЕЛЮ
# ============================================================


def test_other_user_cannot_touch_shift(client, auth_headers, second_user_headers):
    """Чужую смену нельзя изменить/приостановить/возобновить/завершить — 404."""
    shift_id = _start_shift(client, auth_headers)["id"]

    response = client.patch(
        f"/api/v1/shifts/{shift_id}/state",
        json={"durationSeconds": 1},
        headers=second_user_headers,
    )
    assert response.status_code == 404

    response = client.post(
        f"/api/v1/shifts/{shift_id}/pause",
        json={},
        headers=second_user_headers,
    )
    assert response.status_code == 404

    response = client.post(
        f"/api/v1/shifts/{shift_id}/resume",
        headers=second_user_headers,
    )
    assert response.status_code == 404

    response = client.post(
        f"/api/v1/shifts/{shift_id}/complete",
        json={},
        headers=second_user_headers,
    )
    assert response.status_code == 404
