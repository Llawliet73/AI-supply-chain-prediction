"""Provider-agnostic notification abstraction.

* `NotificationProvider` — base class every provider implements.
* `SlackProvider` — HTTP webhook (production-ready).
* `EmailProvider` — interface only; disabled unless `EMAIL_PROVIDER` env is set.
  Adding Resend/SendGrid/SES = subclass `EmailProvider` and register it.

`notify_alert()` fans out to every configured & enabled provider without
breaking the pipeline on individual failures.
"""
from __future__ import annotations

import abc
from typing import Literal

import httpx

from ...config.logging import get_logger
from ...config.settings import settings

logger = get_logger(__name__)

Status = Literal["connected", "not_configured", "disabled"]


class NotificationProvider(abc.ABC):
    name: str = "base"

    @abc.abstractmethod
    async def send_alert(self, *, headline: str, severity: str, country: str | None,
                         industry: str | None, disruption_probability: float | None) -> bool: ...

    @abc.abstractmethod
    def status(self) -> Status: ...


class SlackProvider(NotificationProvider):
    name = "slack"

    def status(self) -> Status:
        return "connected" if settings.SLACK_WEBHOOK_URL else "not_configured"

    async def send_alert(self, *, headline, severity, country, industry, disruption_probability):
        if self.status() != "connected":
            return False
        emoji = {"critical": ":rotating_light:", "high": ":warning:",
                 "medium": ":large_orange_diamond:", "low": ":information_source:"}.get(severity, ":bell:")
        prob = f"\n*Disruption probability:* {disruption_probability:.0%}" if disruption_probability is not None else ""
        text = (f"{emoji} *Supply chain {severity.upper()} alert*\n"
                f"*Country:* {country or 'unknown'}   *Industry:* {industry or 'unknown'}{prob}\n>{headline}")
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=3.0)) as c:
                r = await c.post(settings.SLACK_WEBHOOK_URL, json={"text": text})
            return r.status_code < 400
        except Exception as e:
            logger.warning("slack_post_error", error=type(e).__name__)
            return False


class EmailProvider(NotificationProvider):
    """Base for future Resend/SendGrid/SES adapters. Currently a no-op."""
    name = "email"

    def status(self) -> Status:
        # Enabled only when EMAIL_PROVIDER env is explicitly configured.
        return "connected" if getattr(settings, "EMAIL_PROVIDER", None) else "not_configured"

    async def send_alert(self, **_):
        # No adapter registered yet — safe no-op.
        logger.info("email_provider_noop", reason="no_adapter_registered")
        return False


_PROVIDERS: list[NotificationProvider] = [SlackProvider(), EmailProvider()]


def list_provider_status() -> list[dict]:
    return [{"name": p.name, "status": p.status()} for p in _PROVIDERS]


async def notify_alert(**kwargs) -> dict[str, bool]:
    """Fan out an alert to every provider. Never raises."""
    results: dict[str, bool] = {}
    for p in _PROVIDERS:
        try:
            results[p.name] = await p.send_alert(**kwargs)
        except Exception as e:
            logger.warning("provider_failed", provider=p.name, error=type(e).__name__)
            results[p.name] = False
    return results
