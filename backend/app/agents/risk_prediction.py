"""Agent 3 – Risk Prediction.

For each extracted event, produces:
* `disruption_probability` (0..1)
* `downstream_impact` (free text)
* `reasoning` (free text)
* `confidence` (0..1)

Persists a `RiskPrediction` row per event and an `Alert` row when severity
crosses the alerting threshold (medium+ by default).
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import (
    Alert,
    AlertStatusEnum,
    Event,
    NewsArticle,
    RiskPrediction,
    SeverityEnum,
)
from ..services.llm_client import LLMClient
from ..services.slack_notifier import post_slack_alert  # legacy, kept for compat
from ..services.notifications import notify_alert
from ..config.settings import settings
from .base import AgentError, BaseAgent

SYSTEM_PROMPT = """\
You are a supply-chain risk forecasting model. Given an extracted disruption
event, predict the downstream supply chain risk. Return ONLY valid JSON:

{
  "disruption_probability": <float 0..1>,
  "downstream_impact": "<2-4 sentences describing concrete downstream effects>",
  "reasoning": "<2-3 sentence justification grounded in the event facts>",
  "confidence": <float 0..1>
}

No markdown, no fences.
"""

_ALERTING_SEVERITIES = {SeverityEnum.medium, SeverityEnum.high, SeverityEnum.critical}
_SEVERITY_ORDER = {
    SeverityEnum.low: 0,
    SeverityEnum.medium: 1,
    SeverityEnum.high: 2,
    SeverityEnum.critical: 3,
}


def _slack_threshold_met(severity: SeverityEnum) -> bool:
    try:
        threshold = SeverityEnum(settings.SLACK_ALERT_MIN_SEVERITY.lower())
    except (ValueError, AttributeError):
        threshold = SeverityEnum.high
    return _SEVERITY_ORDER[severity] >= _SEVERITY_ORDER[threshold]


def _clamp01(v: Any, default: float = 0.5) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return max(0.0, min(1.0, f))


class RiskPredictionAgent(BaseAgent):
    name = "risk_prediction"

    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    async def _execute(self, ctx: dict[str, Any]) -> dict[str, Any]:
        session: AsyncSession = ctx["session"]
        event_ids: list[str] = ctx.get("event_ids") or []
        if not event_ids:
            ctx["prediction_ids"] = []
            return ctx

        events_result = await session.execute(
            select(Event, NewsArticle)
            .join(NewsArticle, Event.article_id == NewsArticle.id)
            .where(Event.id.in_(event_ids))
        )
        rows = events_result.all()
        if not rows:
            raise AgentError("No events found for prediction")

        prediction_ids: list[str] = []
        for event, article in rows:
            user_prompt = (
                f"Article: {article.title}\n"
                f"Country: {event.country or 'unknown'}\n"
                f"Industry: {event.industry or 'unknown'}\n"
                f"Event type: {event.event_type.value}\n"
                f"Severity: {event.severity.value}\n"
                f"Event summary: {event.summary}\n"
            )
            parsed = await self._llm.complete_json(SYSTEM_PROMPT, user_prompt)
            if not isinstance(parsed, dict):
                parsed = {}
            prediction = RiskPrediction(
                event_id=event.id,
                disruption_probability=_clamp01(parsed.get("disruption_probability")),
                downstream_impact=(parsed.get("downstream_impact") or "").strip()[:4000]
                or "Downstream impact could not be reliably estimated.",
                reasoning=(parsed.get("reasoning") or "").strip()[:4000]
                or "No reasoning produced.",
                confidence=_clamp01(parsed.get("confidence")),
                model=self._llm.model,
            )
            session.add(prediction)
            await session.flush()
            prediction_ids.append(str(prediction.id))

            if event.severity in _ALERTING_SEVERITIES:
                alert = Alert(
                    event_id=event.id,
                    prediction_id=prediction.id,
                    headline=event.summary[:500],
                    severity=event.severity,
                    status=AlertStatusEnum.open,
                    meta={
                        "country": event.country,
                        "industry": event.industry,
                        "event_type": event.event_type.value,
                    },
                )
                session.add(alert)
                # Opt-in Slack notification for medium+ (configurable).
                if _slack_threshold_met(event.severity):
                    await post_slack_alert(
                        headline=event.summary[:500],
                        severity=event.severity.value,
                        country=event.country,
                        industry=event.industry,
                        disruption_probability=prediction.disruption_probability,
                    )

        ctx["prediction_ids"] = prediction_ids
        return ctx
