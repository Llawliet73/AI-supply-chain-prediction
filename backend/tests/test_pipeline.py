"""Ingest + agent pipeline test with the LLM mocked."""
from unittest.mock import patch

import pytest


FAKE_EVENT = {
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

FAKE_RISK = {
    "disruption_probability": 0.8,
    "downstream_impact": "Significant parts shortage for tier-1 suppliers.",
    "reasoning": "Plants in affected region account for major share of components.",
    "confidence": 0.85,
}

FAKE_MITIGATION = {
    "strategies": ["Diversify suppliers", "Use alternative ports"],
    "inventory_actions": ["Increase safety stock by 30%"],
    "supplier_alternatives": ["South Korea", "Thailand"],
    "recovery_days_estimate": 21,
    "priority": "high",
}


async def _fake_complete_json(self, system_prompt, user_prompt, **kwargs):
    if "extract" in system_prompt.lower() or "disruption events" in system_prompt.lower():
        return FAKE_EVENT
    if "forecast" in system_prompt.lower() or "downstream supply chain risk" in system_prompt.lower():
        return FAKE_RISK
    return FAKE_MITIGATION


@pytest.mark.asyncio
async def test_ingest_news_runs_pipeline(client, registered_user):
    with patch(
        "app.services.llm_client.LLMClient.complete_json", new=_fake_complete_json
    ):
        r = await client.post(
            "/api/v1/ingest-news",
            headers={"Authorization": f"Bearer {registered_user['token']}"},
            json={
                "title": "Major earthquake hits Japan's automotive belt",
                "content": "A magnitude 7.2 earthquake struck Aichi prefecture on Tuesday, "
                "halting production at three Toyota plants. Suppliers reported delays...",
                "source": "Reuters",
                "url": "https://example.com/news/japan-quake",
                "provider": "manual",
            },
        )
    assert r.status_code == 200, r.text
    body = r.json()["data"]
    assert body["events"], "expected at least one event"
    assert body["predictions"], "expected at least one prediction"
    assert body["mitigations"], "expected at least one mitigation plan"


@pytest.mark.asyncio
async def test_ingest_news_deduplicates(client, registered_user):
    payload = {
        "title": "Cyberattack disrupts global port operator",
        "content": "Ransomware attack against a major port operator stops container traffic at five terminals.",
        "source": "Bloomberg",
        "provider": "manual",
    }
    with patch(
        "app.services.llm_client.LLMClient.complete_json", new=_fake_complete_json
    ):
        first = await client.post(
            "/api/v1/ingest-news",
            headers={"Authorization": f"Bearer {registered_user['token']}"},
            json=payload,
        )
        second = await client.post(
            "/api/v1/ingest-news",
            headers={"Authorization": f"Bearer {registered_user['token']}"},
            json=payload,
        )
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["data"]["article_id"] == second.json()["data"]["article_id"]


@pytest.mark.asyncio
async def test_ingest_validation_short_content(client, registered_user):
    r = await client.post(
        "/api/v1/ingest-news",
        headers={"Authorization": f"Bearer {registered_user['token']}"},
        json={"title": "hi", "content": "nope", "provider": "manual"},
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
