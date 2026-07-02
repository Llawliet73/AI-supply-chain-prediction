"""Tests for the new endpoints and services added in the second iteration."""
import math
from unittest.mock import patch

import pytest

from app.services.embeddings import EMBEDDING_DIM, embed_text
from app.services.news_providers import list_available_providers


def test_embed_text_is_normalized():
    v = embed_text("Supply chain disruption in Japan automotive industry")
    assert len(v) == EMBEDDING_DIM
    assert math.isclose(math.sqrt(sum(x * x for x in v)), 1.0, rel_tol=1e-6)


def test_embed_text_empty_is_zero_vector():
    v = embed_text("")
    assert len(v) == EMBEDDING_DIM
    assert all(x == 0.0 for x in v)


def test_provider_registry_includes_all_three():
    from app.services.news_providers import _REGISTRY

    assert set(_REGISTRY.keys()) == {"newsapi", "gnews", "rss"}


def test_only_configured_providers_are_listed():
    # NEWS_API_KEY is set in .env; GNews/RSS are not by default.
    available = list_available_providers()
    assert "newsapi" in available


_FAKE = {
    "events": [
        {
            "country": "Japan",
            "industry": "automotive",
            "event_type": "natural_disaster",
            "severity": "high",
            "confidence": 0.9,
            "summary": "Earthquake disrupts auto manufacturing in Japan",
        }
    ]
}


async def _fake_llm(self, system_prompt, user_prompt, **_):
    if "extract" in system_prompt.lower():
        return _FAKE
    if "forecast" in system_prompt.lower():
        return {
            "disruption_probability": 0.8,
            "downstream_impact": "x",
            "reasoning": "y",
            "confidence": 0.85,
        }
    return {
        "strategies": ["a"],
        "inventory_actions": ["b"],
        "supplier_alternatives": ["c"],
        "recovery_days_estimate": 14,
        "priority": "high",
    }


@pytest.mark.asyncio
async def test_alert_status_transition(client, registered_user):
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    with patch("app.services.llm_client.LLMClient.complete_json", new=_fake_llm):
        await client.post(
            "/api/v1/ingest-news",
            headers=headers,
            json={
                "title": "Massive typhoon halts key semiconductor supply route",
                "content": "A super typhoon has closed the port of Kaohsiung, "
                "stopping semiconductor exports to major automotive OEMs.",
                "provider": "manual",
            },
        )

    alerts = await client.get("/api/v1/supply-alerts", headers=headers)
    assert alerts.status_code == 200
    items = alerts.json()["data"]
    assert items, "expected at least one alert"

    alert_id = items[0]["id"]
    r = await client.patch(
        f"/api/v1/supply-alerts/{alert_id}",
        headers=headers,
        json={"status": "acknowledged"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["status"] == "acknowledged"


@pytest.mark.asyncio
async def test_similar_events_returns_list(client, registered_user):
    headers = {"Authorization": f"Bearer {registered_user['token']}"}
    with patch("app.services.llm_client.LLMClient.complete_json", new=_fake_llm):
        ingest = await client.post(
            "/api/v1/ingest-news",
            headers=headers,
            json={
                "title": "Hurricane shuts Gulf of Mexico refineries",
                "content": "A category 4 hurricane forced the shutdown of major refineries.",
                "provider": "manual",
            },
        )
    events = ingest.json()["data"]["events"]
    assert events
    event_id = events[0]["id"]

    r = await client.get(
        f"/api/v1/events/{event_id}/similar?limit=3", headers=headers
    )
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert isinstance(body["data"], list)
