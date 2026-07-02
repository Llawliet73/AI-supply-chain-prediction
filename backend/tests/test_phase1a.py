"""Tests for Phase 1a: analytics, agent stats, notification settings."""
import pytest


@pytest.mark.asyncio
async def test_analytics_summary(client, registered_user):
    h = {"Authorization": f"Bearer {registered_user['token']}"}
    r = await client.get("/api/v1/analytics/summary", headers=h)
    assert r.status_code == 200
    d = r.json()["data"]
    for key in ("total_articles", "today_articles", "events_detected",
                "active_alerts", "critical_alerts", "avg_risk_score",
                "mitigation_plans", "predictions_generated",
                "processing_success_rate", "system_health"):
        assert key in d


@pytest.mark.asyncio
async def test_analytics_timeseries(client, registered_user):
    h = {"Authorization": f"Bearer {registered_user['token']}"}
    r = await client.get("/api/v1/analytics/timeseries?days=7", headers=h)
    assert r.status_code == 200
    d = r.json()["data"]
    for key in ("alerts_over_time", "severity_breakdown", "top_countries",
                "top_industries", "risk_trend"):
        assert isinstance(d[key], list)


@pytest.mark.asyncio
async def test_analytics_summary_requires_auth(client):
    r = await client.get("/api/v1/analytics/summary")
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_agents_stats(client, registered_user):
    h = {"Authorization": f"Bearer {registered_user['token']}"}
    r = await client.get("/api/v1/agents/stats", headers=h)
    assert r.status_code == 200
    d = r.json()["data"]
    assert len(d) == 4
    names = {a["name"] for a in d}
    assert names == {"news_ingestion", "event_extraction",
                     "risk_prediction", "mitigation_planner"}
    for a in d:
        for key in ("display_name", "total_runs", "last_execution",
                    "success_rate", "downstream_output"):
            assert key in a


@pytest.mark.asyncio
async def test_notification_settings_default_and_update(client, registered_user):
    h = {"Authorization": f"Bearer {registered_user['token']}"}
    r = await client.get("/api/v1/settings/notifications", headers=h)
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["slack_enabled"] is True
    assert d["email_enabled"] is False
    assert any(p["name"] == "slack" for p in d["providers"])
    assert any(p["name"] == "email" for p in d["providers"])

    upd = await client.put(
        "/api/v1/settings/notifications", headers=h,
        json={"slack_enabled": False, "email_enabled": True,
              "email_address": "ops@example.com"},
    )
    assert upd.status_code == 200
    d2 = upd.json()["data"]
    assert d2["slack_enabled"] is False
    assert d2["email_enabled"] is True
    assert d2["email_address"] == "ops@example.com"


@pytest.mark.asyncio
async def test_notification_settings_rejects_unknown_fields(client, registered_user):
    h = {"Authorization": f"Bearer {registered_user['token']}"}
    r = await client.put(
        "/api/v1/settings/notifications", headers=h, json={"evil": True},
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_notification_settings_requires_auth(client):
    r = await client.get("/api/v1/settings/notifications")
    assert r.status_code == 401
