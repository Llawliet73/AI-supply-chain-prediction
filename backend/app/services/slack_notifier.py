"""Slack notifier (opt-in).

Enabled only when `SLACK_WEBHOOK_URL` is set. Failures are logged and never
propagate — alerting must never break the pipeline.
"""
from __future__ import annotations

import httpx

from ..config.logging import get_logger
from ..config.settings import settings

logger = get_logger(__name__)


async def post_slack_alert(
    *,
    headline: str,
    severity: str,
    country: str | None,
    industry: str | None,
    disruption_probability: float | None = None,
) -> bool:
    """Send a compact alert to Slack. Returns True on success."""
    webhook = settings.SLACK_WEBHOOK_URL
    if not webhook:
        return False

    emoji = {
        "critical": ":rotating_light:",
        "high": ":warning:",
        "medium": ":large_orange_diamond:",
        "low": ":information_source:",
    }.get(severity.lower(), ":bell:")

    probability_line = (
        f"\n*Disruption probability:* {disruption_probability:.0%}"
        if disruption_probability is not None
        else ""
    )
    text = (
        f"{emoji} *Supply chain {severity.upper()} alert*\n"
        f"*Country:* {country or 'unknown'}   *Industry:* {industry or 'unknown'}"
        f"{probability_line}\n>{headline}"
    )
    payload = {"text": text}

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=3.0)) as client:
            resp = await client.post(webhook, json=payload)
        if resp.status_code >= 400:
            logger.warning("slack_post_failed", status=resp.status_code)
            return False
        return True
    except Exception as exc:  # noqa: BLE001 – Slack must never crash the pipeline
        logger.warning("slack_post_error", error=type(exc).__name__)
        return False
