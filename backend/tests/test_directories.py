SETTINGS_PAYLOAD = {
    "fuelConsumption": 12.0,
    "fuelPrice": 55.0,
    "repairCost": 3.0,
    "additionalCosts": 10.0,
}

PRICING_PAYLOAD = {
    "receivingFee": 60.0,
    "deliveryFee": 110.0,
    "pricePerKg": 6.0,
    "pricePerKm": 11.0,
    "baseCoefficient": 1.2,
}

X5_PAYLOAD = {
    "pickupPrice": 260.0,
    "deliveryPrice": 160.0,
    "perKmPrice": 30.0,
    "perKgPrice": 12.0,
}

MAGNIT_PAYLOAD = {
    "pickupPrice": 270.0,
    "deliveryPrice": 170.0,
    "perKmPrice": 35.0,
    "perKgPrice": 14.0,
}


def test_get_directories_empty(client, auth_headers):
    """Пока справочников нет — возвращаются null-объекты и status=success."""
    response = client.get("/api/v1/directories", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data == {
        "status": "success",
        "settings": None,
        "pricing": None,
        "x5Settings": None,
        "magnitSettings": None,
    }


def test_directories_require_auth(client):
    response = client.get("/api/v1/directories")
    assert response.status_code in (401, 403)


def test_update_settings_creates_then_increments_version(client, auth_headers):
    # Создание
    response = client.post(
        "/api/v1/directories/settings", json=SETTINGS_PAYLOAD, headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    settings = data["settings"]
    assert settings["fuelConsumption"] == 12.0
    assert settings["fuelPrice"] == 55.0
    assert settings["repairCost"] == 3.0
    assert settings["additionalCosts"] == 10.0
    assert settings["version"] == 1

    # Обновление: та же запись, версия увеличивается
    updated_payload = dict(SETTINGS_PAYLOAD, fuelPrice=60.0)
    response = client.post(
        "/api/v1/directories/settings", json=updated_payload, headers=auth_headers
    )
    assert response.status_code == 200
    settings = response.json()["settings"]
    assert settings["id"] == data["settings"]["id"]
    assert settings["fuelPrice"] == 60.0
    assert settings["version"] == 2

    # GET отдаёт актуальные значения
    response = client.get("/api/v1/directories", headers=auth_headers)
    assert response.status_code == 200
    got = response.json()["settings"]
    assert got["id"] == data["settings"]["id"]
    assert got["fuelPrice"] == 60.0
    assert got["version"] == 2


def test_update_settings_defaults_when_empty_payload(client, auth_headers):
    response = client.post("/api/v1/directories/settings", json={}, headers=auth_headers)
    assert response.status_code == 200
    settings = response.json()["settings"]
    assert settings["fuelConsumption"] == 10.0
    assert settings["fuelPrice"] == 50.0
    assert settings["repairCost"] == 2.0
    assert settings["additionalCosts"] == 0.0
    assert settings["version"] == 1


def test_update_pricing_creates_then_increments_version(client, auth_headers):
    response = client.post(
        "/api/v1/directories/pricing", json=PRICING_PAYLOAD, headers=auth_headers
    )
    assert response.status_code == 200
    pricing = response.json()["pricing"]
    assert pricing["receivingFee"] == 60.0
    assert pricing["deliveryFee"] == 110.0
    assert pricing["pricePerKg"] == 6.0
    assert pricing["pricePerKm"] == 11.0
    assert pricing["baseCoefficient"] == 1.2
    assert pricing["version"] == 1
    pricing_id = pricing["id"]

    updated_payload = dict(PRICING_PAYLOAD, deliveryFee=120.0)
    response = client.post(
        "/api/v1/directories/pricing", json=updated_payload, headers=auth_headers
    )
    assert response.status_code == 200
    pricing = response.json()["pricing"]
    assert pricing["id"] == pricing_id
    assert pricing["deliveryFee"] == 120.0
    assert pricing["version"] == 2

    response = client.get("/api/v1/directories", headers=auth_headers)
    assert response.json()["pricing"]["deliveryFee"] == 120.0
    assert response.json()["pricing"]["version"] == 2


def test_update_pricing_defaults_when_empty_payload(client, auth_headers):
    response = client.post("/api/v1/directories/pricing", json={}, headers=auth_headers)
    assert response.status_code == 200
    pricing = response.json()["pricing"]
    assert pricing["receivingFee"] == 50.0
    assert pricing["deliveryFee"] == 100.0
    assert pricing["pricePerKg"] == 5.0
    assert pricing["pricePerKm"] == 10.0
    assert pricing["baseCoefficient"] == 1.0


def test_update_x5_creates_then_increments_version(client, auth_headers):
    response = client.post("/api/v1/directories/x5", json=X5_PAYLOAD, headers=auth_headers)
    assert response.status_code == 200
    x5 = response.json()["x5Settings"]
    assert x5["pickupPrice"] == 260.0
    assert x5["deliveryPrice"] == 160.0
    assert x5["perKmPrice"] == 30.0
    assert x5["perKgPrice"] == 12.0
    assert x5["version"] == 1

    updated_payload = dict(X5_PAYLOAD, pickupPrice=280.0)
    response = client.post("/api/v1/directories/x5", json=updated_payload, headers=auth_headers)
    assert response.status_code == 200
    x5 = response.json()["x5Settings"]
    assert x5["pickupPrice"] == 280.0
    assert x5["version"] == 2

    response = client.get("/api/v1/directories", headers=auth_headers)
    assert response.json()["x5Settings"]["pickupPrice"] == 280.0


def test_update_x5_defaults_when_empty_payload(client, auth_headers):
    response = client.post("/api/v1/directories/x5", json={}, headers=auth_headers)
    assert response.status_code == 200
    x5 = response.json()["x5Settings"]
    assert x5["pickupPrice"] == 250.0
    assert x5["deliveryPrice"] == 150.0
    assert x5["perKmPrice"] == 25.0
    assert x5["perKgPrice"] == 10.0


def test_update_magnit_creates_then_increments_version(client, auth_headers):
    response = client.post("/api/v1/directories/magnit", json=MAGNIT_PAYLOAD, headers=auth_headers)
    assert response.status_code == 200
    magnit = response.json()["magnitSettings"]
    assert magnit["pickupPrice"] == 270.0
    assert magnit["deliveryPrice"] == 170.0
    assert magnit["perKmPrice"] == 35.0
    assert magnit["perKgPrice"] == 14.0
    assert magnit["version"] == 1
    magnit_id = magnit["id"]

    updated_payload = dict(MAGNIT_PAYLOAD, pickupPrice=290.0)
    response = client.post("/api/v1/directories/magnit", json=updated_payload, headers=auth_headers)
    assert response.status_code == 200
    magnit = response.json()["magnitSettings"]
    assert magnit["id"] == magnit_id
    assert magnit["pickupPrice"] == 290.0
    assert magnit["version"] == 2

    response = client.get("/api/v1/directories", headers=auth_headers)
    data = response.json()
    assert data["magnitSettings"]["pickupPrice"] == 290.0
    assert data["magnitSettings"]["version"] == 2
    # X5 при этом остаётся нетронутым
    assert data["x5Settings"] is None


def test_update_magnit_defaults_when_empty_payload(client, auth_headers):
    response = client.post("/api/v1/directories/magnit", json={}, headers=auth_headers)
    assert response.status_code == 200
    magnit = response.json()["magnitSettings"]
    assert magnit["pickupPrice"] == 250.0
    assert magnit["deliveryPrice"] == 150.0
    assert magnit["perKmPrice"] == 25.0
    assert magnit["perKgPrice"] == 10.0
    assert magnit["version"] == 1


def test_magnit_and_x5_settings_are_independent(client, auth_headers):
    """Справочники X5 и Магнит не перезаписывают друг друга."""
    client.post("/api/v1/directories/x5", json=X5_PAYLOAD, headers=auth_headers)
    client.post("/api/v1/directories/magnit", json=MAGNIT_PAYLOAD, headers=auth_headers)

    data = client.get("/api/v1/directories", headers=auth_headers).json()
    assert data["x5Settings"]["pickupPrice"] == 260.0
    assert data["magnitSettings"]["pickupPrice"] == 270.0


def test_directories_update_requires_auth(client):
    for path in (
        "/api/v1/directories/settings",
        "/api/v1/directories/pricing",
        "/api/v1/directories/x5",
        "/api/v1/directories/magnit",
    ):
        response = client.post(path, json={})
        assert response.status_code in (401, 403), path
