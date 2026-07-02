"""RSS / Atom feed provider.

Configuration:
* `RSS_FEEDS` – comma-separated list of feed URLs.

Requires no API key. Uses `feedparser` for parsing; runs the (sync) parser
inside a thread pool so it does not block the event loop.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from time import mktime

import feedparser

from ...config.logging import get_logger
from ...config.settings import settings
from .base import NewsProvider, NewsProviderError, RawArticle

logger = get_logger(__name__)


def _to_dt(struct_time) -> datetime:
    if struct_time is None:
        return datetime.now(timezone.utc)
    try:
        return datetime.fromtimestamp(mktime(struct_time), tz=timezone.utc)
    except (TypeError, OverflowError, ValueError):
        return datetime.now(timezone.utc)


def _parse_feed(url: str, max_items: int) -> list[RawArticle]:
    parsed = feedparser.parse(url)
    entries = getattr(parsed, "entries", []) or []
    source = getattr(parsed.feed, "title", None) if getattr(parsed, "feed", None) else None
    out: list[RawArticle] = []
    for entry in entries[:max_items]:
        title = (getattr(entry, "title", "") or "").strip()
        summary = (getattr(entry, "summary", "") or getattr(entry, "description", "") or "").strip()
        if not title or not summary:
            continue
        published = _to_dt(getattr(entry, "published_parsed", None))
        out.append(
            RawArticle(
                title=title,
                content=summary,
                source=source,
                url=getattr(entry, "link", None),
                author=getattr(entry, "author", None),
                language="en",
                published_at=published,
                provider="rss",
            )
        )
    return out


class RSSProvider(NewsProvider):
    name = "rss"

    def __init__(self, feeds: list[str] | None = None) -> None:
        raw = feeds if feeds is not None else (settings.RSS_FEEDS or "")
        self._feeds = [
            f.strip()
            for f in (raw if isinstance(raw, list) else raw.split(","))
            if f and f.strip()
        ]

    def is_configured(self) -> bool:
        return bool(self._feeds)

    async def fetch(
        self,
        query: str,  # noqa: ARG002 – RSS feeds have no search endpoint
        *,
        page_size: int = 10,
        language: str = "en",  # noqa: ARG002
    ) -> list[RawArticle]:
        if not self.is_configured():
            raise NewsProviderError("No RSS_FEEDS configured")

        per_feed = max(1, min(page_size, 50))
        try:
            batches = await asyncio.gather(
                *[asyncio.to_thread(_parse_feed, url, per_feed) for url in self._feeds],
                return_exceptions=True,
            )
        except Exception as exc:  # noqa: BLE001
            raise NewsProviderError(f"RSS fetch failed: {exc}") from exc

        results: list[RawArticle] = []
        for batch in batches:
            if isinstance(batch, Exception):
                logger.warning("rss_feed_failed", error=type(batch).__name__)
                continue
            results.extend(batch)

        logger.info("news_provider_fetched", provider=self.name, count=len(results))
        # Cap at page_size to keep the pipeline predictable.
        return results[:page_size]
