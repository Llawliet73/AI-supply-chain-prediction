"""NewsAPI.org implementation of the `NewsProvider` contract.

* API key is read from environment only (never logged).
* Retries with exponential backoff for 5xx / network failures.
* 8-second per-request timeout.
* If the provider is misconfigured or unreachable, `fetch` raises
  `NewsProviderError`; callers catch this and fall back to manual ingest.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import httpx

from ...config.logging import get_logger
from ...config.settings import settings
from .base import NewsProvider, NewsProviderError, RawArticle

logger = get_logger(__name__)

NEWSAPI_ENDPOINT = "https://newsapi.org/v2/everything"
DEFAULT_TIMEOUT = httpx.Timeout(8.0, connect=4.0)


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        # NewsAPI publishes ISO8601 with trailing Z.
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


class NewsAPIProvider(NewsProvider):
    name = "newsapi"

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key or settings.NEWS_API_KEY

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
            raise NewsProviderError("NEWS_API_KEY is not configured")

        params = {
            "q": query,
            "pageSize": max(1, min(page_size, 50)),
            "language": language,
            "sortBy": "publishedAt",
        }
        headers = {
            # Key sent via header, not query-string, so it cannot leak via logs.
            "X-Api-Key": self._api_key,
            "User-Agent": f"{settings.APP_NAME}/{settings.APP_VERSION}",
        }

        last_exc: Exception | None = None
        for attempt in range(1, 4):
            try:
                async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
                    resp = await client.get(NEWSAPI_ENDPOINT, params=params, headers=headers)
                if resp.status_code == 401:
                    raise NewsProviderError("NewsAPI authentication failed")
                if resp.status_code == 429:
                    raise NewsProviderError("NewsAPI rate limit exceeded")
                resp.raise_for_status()
                payload = resp.json()
                if payload.get("status") != "ok":
                    raise NewsProviderError(
                        f"NewsAPI error: {payload.get('code', 'unknown')}"
                    )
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
                        author=a.get("author"),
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
                # Don't retry on hard auth errors – they won't recover.
                if isinstance(exc, NewsProviderError) and "auth" in str(exc).lower():
                    break
                logger.warning(
                    "news_provider_retry",
                    provider=self.name,
                    attempt=attempt,
                    error=type(exc).__name__,
                )
                await asyncio.sleep(2 ** (attempt - 1))

        raise NewsProviderError(f"NewsAPI fetch failed: {last_exc}")
