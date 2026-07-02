"""GNews.io implementation of the NewsProvider contract.

Configuration:
* `GNEWS_API_KEY` – required to enable this provider.

Follows the same resiliency contract as `NewsAPIProvider`:
* Retries with exponential backoff.
* Per-request timeout.
* Key is sent via query-string param (GNews spec) but stripped from any log
  output – we never log the raw URL.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import httpx

from ...config.logging import get_logger
from ...config.settings import settings
from .base import NewsProvider, NewsProviderError, RawArticle

logger = get_logger(__name__)

GNEWS_ENDPOINT = "https://gnews.io/api/v4/search"
DEFAULT_TIMEOUT = httpx.Timeout(8.0, connect=4.0)


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


class GNewsProvider(NewsProvider):
    name = "gnews"

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key or settings.GNEWS_API_KEY

    def is_configured(self) -> bool:
        return bool(self._api_key)

    async def fetch(
        self,
        query: str,
        *,
        page_size: int = 10,
        language: str = "en",
    ) -> list[RawArticle]:
        if not self.is_configured():
            raise NewsProviderError("GNEWS_API_KEY is not configured")

        params = {
            "q": query,
            "max": max(1, min(page_size, 100)),
            "lang": language,
            "apikey": self._api_key,
            "sortby": "publishedAt",
        }
        headers = {"User-Agent": f"{settings.APP_NAME}/{settings.APP_VERSION}"}

        last_exc: Exception | None = None
        for attempt in range(1, 4):
            try:
                async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
                    resp = await client.get(GNEWS_ENDPOINT, params=params, headers=headers)
                if resp.status_code in (401, 403):
                    raise NewsProviderError("GNews authentication failed")
                if resp.status_code == 429:
                    raise NewsProviderError("GNews rate limit exceeded")
                resp.raise_for_status()
                payload = resp.json()
                articles_raw = payload.get("articles", []) or []
                logger.info(
                    "news_provider_fetched",
                    provider=self.name,
                    count=len(articles_raw),
                    attempt=attempt,
                )
                return [
                    RawArticle(
                        title=(a.get("title") or "").strip(),
                        content=(a.get("content") or a.get("description") or "").strip(),
                        source=(a.get("source") or {}).get("name"),
                        url=a.get("url"),
                        author=None,
                        language=language,
                        published_at=_parse_iso(a.get("publishedAt"))
                        or datetime.now(timezone.utc),
                        provider=self.name,
                    )
                    for a in articles_raw
                    if a.get("title") and (a.get("content") or a.get("description"))
                ]
            except (httpx.HTTPError, NewsProviderError) as exc:
                last_exc = exc
                if isinstance(exc, NewsProviderError) and "auth" in str(exc).lower():
                    break
                logger.warning(
                    "news_provider_retry",
                    provider=self.name,
                    attempt=attempt,
                    error=type(exc).__name__,
                )
                await asyncio.sleep(2 ** (attempt - 1))

        raise NewsProviderError(f"GNews fetch failed: {last_exc}")
