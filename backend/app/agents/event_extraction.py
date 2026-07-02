"""Agent 2 – Event Extraction.

Uses the LLM to extract structured supply-chain disruption events from an
article. Returns a list of dicts validated against `EventTypeEnum` /
`SeverityEnum`. Unknown enum values are coerced to safe defaults so a bad LLM
response never crashes the pipeline.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import Event, EventTypeEnum, NewsArticle, SeverityEnum
from ..services.embeddings import embed_text
from ..services.llm_client import LLMClient
from .base import AgentError, BaseAgent

SYSTEM_PROMPT = """\
You are a supply-chain risk analyst. Read the news article and extract any
supply-chain DISRUPTION events. Return ONLY valid JSON with this exact shape:

{
  "events": [
    {
      "country": "<country or null>",
      "industry": "<industry or null>",
      "event_type": "<one of: natural_disaster, geopolitical, pandemic, cyberattack, labor_strike, logistics_failure, regulatory, supplier_bankruptcy, other>",
      "severity": "<one of: low, medium, high, critical>",
      "confidence": <float 0..1>,
      "summary": "<one or two concise sentences>"
    }
  ]
}

If there is no disruption event, return {"events": []}. Do not include
markdown, code fences, or commentary.
"""


def _coerce_event(raw: dict[str, Any]) -> dict[str, Any]:
    try:
        event_type = EventTypeEnum(raw.get("event_type"))
    except ValueError:
        event_type = EventTypeEnum.other
    try:
        severity = SeverityEnum(raw.get("severity"))
    except ValueError:
        severity = SeverityEnum.low
    conf = raw.get("confidence")
    try:
        conf = float(conf)
    except (TypeError, ValueError):
        conf = 0.5
    conf = max(0.0, min(1.0, conf))
    return {
        "country": (raw.get("country") or None),
        "industry": (raw.get("industry") or None),
        "event_type": event_type,
        "severity": severity,
        "confidence": conf,
        "summary": (raw.get("summary") or "").strip()[:1000],
    }


class EventExtractionAgent(BaseAgent):
    name = "event_extraction"

    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    async def _execute(self, ctx: dict[str, Any]) -> dict[str, Any]:
        session: AsyncSession = ctx["session"]
        article_id: str = ctx["article_id"]

        result = await session.execute(
            select(NewsArticle).where(NewsArticle.id == article_id)
        )
        article = result.scalar_one_or_none()
        if article is None:
            raise AgentError(f"Article {article_id} not found")

        # If we've already extracted events for this article, reuse them.
        existing = await session.execute(select(Event).where(Event.article_id == article_id))
        existing_events = existing.scalars().all()
        if existing_events:
            ctx["event_ids"] = [str(e.id) for e in existing_events]
            return ctx

        # Truncate the article to keep prompts cheap; the title is the strongest signal.
        user_prompt = (
            f"Title: {article.title}\n\n"
            f"Source: {article.source or 'unknown'}\n\n"
            f"Article:\n{article.content[:6000]}"
        )

        parsed = await self._llm.complete_json(SYSTEM_PROMPT, user_prompt)
        events_raw = parsed.get("events", []) if isinstance(parsed, dict) else []
        if not isinstance(events_raw, list):
            events_raw = []

        created_ids: list[str] = []
        for raw in events_raw[:10]:  # hard cap to bound DB writes
            if not isinstance(raw, dict):
                continue
            ev_data = _coerce_event(raw)
            if not ev_data["summary"]:
                continue
            event = Event(
                article_id=article.id,
                country=ev_data["country"],
                industry=ev_data["industry"],
                event_type=ev_data["event_type"],
                severity=ev_data["severity"],
                confidence=ev_data["confidence"],
                summary=ev_data["summary"],
                raw=raw,
                # Semantic vector powers the /events/{id}/similar endpoint.
                embedding=embed_text(
                    f"{ev_data['country'] or ''} {ev_data['industry'] or ''} "
                    f"{ev_data['event_type'].value} {ev_data['summary']}"
                ),
            )
            session.add(event)
            await session.flush()
            created_ids.append(str(event.id))

        ctx["event_ids"] = created_ids
        return ctx
