import pytest


def test_root_returns_api_banner(client):
    """Корневой эндпоинт отвечает и отдаёт ожидаемый баннер."""
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"message": "FinFlow API", "docs": "/docs"}


def test_openapi_contains_key_routes(client):
    """OpenAPI-схема строится и содержит ключевые эндпоинты."""
    response = client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    for expected in [
        "/api/v1/auth/register",
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
        "/api/v1/auth/logout",
        "/api/v1/auth/hello",
        "/api/v1/sync/today",
        "/api/v1/directories",
        "/api/v1/shifts/start",
        "/api/v1/shifts/{shift_id}/state",
        "/api/v1/shifts/{shift_id}/pause",
        "/api/v1/shifts/{shift_id}/resume",
        "/api/v1/shifts/{shift_id}/complete",
        "/api/v1/orders",
        "/api/v1/orders/{order_id}/complete",
        "/api/v1/directories/settings",
        "/api/v1/directories/pricing",
        "/api/v1/directories/x5",
        "/api/v1/analytics",
        "/api/v1/analytics/order/{order_id}",
    ]:
        assert expected in paths, f"Маршрут {expected} отсутствует в OpenAPI"


def test_metrics_endpoint_available(client):
    """Prometheus-метрики отдаются."""
    response = client.get("/metrics")
    assert response.status_code == 200


@pytest.mark.parametrize(
    "path,expected_message",
    [
        ("/api/v1/finances/", "Finances module (stub)"),
        ("/api/v1/billing/", "Billing module (stub)"),
        ("/api/v1/notifications/", "Notifications module (stub)"),
    ],
)
def test_stub_modules_respond(client, path, expected_message):
    """Модули-заглушки подключены к приложению и отвечают 200."""
    response = client.get(path)
    assert response.status_code == 200
    assert response.json()["message"] == expected_message
