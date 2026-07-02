"""Auth + health + validation integration tests."""
import pytest


@pytest.mark.asyncio
async def test_health(client):
    r = await client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] in ("ok", "degraded")
    assert body["checks"]["database"] == "ok"


@pytest.mark.asyncio
async def test_register_login_and_me(client, registered_user):
    token = registered_user["token"]
    # Use the token to hit a protected route (alerts is the simplest).
    r = await client.get(
        "/api/v1/supply-alerts", headers={"Authorization": f"Bearer {token}"}
    )
    assert r.status_code == 200
    assert r.json()["success"] is True


@pytest.mark.asyncio
async def test_register_rejects_short_password(client):
    r = await client.post(
        "/api/v1/auth/register",
        json={"email": "x@y.com", "password": "short", "full_name": None},
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


@pytest.mark.asyncio
async def test_register_rejects_unknown_fields(client):
    r = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "x@y.com",
            "password": "GoodPassw0rd!",
            "evil_field": "drop table",
        },
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_login_invalid_credentials(client):
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword123!"},
    )
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "auth_invalid"


@pytest.mark.asyncio
async def test_alerts_requires_auth(client):
    r = await client.get("/api/v1/supply-alerts")
    assert r.status_code == 401
