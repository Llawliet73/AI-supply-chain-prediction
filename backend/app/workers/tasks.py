"""Background job tasks (RQ workers execute these).

Each task creates its own event loop + DB session because RQ workers are
synchronous processes. Tasks are idempotent and never crash the worker on a
per-article failure — they log and continue.
"""
from __future__ import annotations

import asyncio
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..config.logging import configure_logging, get_logger
from ..db.session import AsyncSessionLocal
from ..orchestration.graph import build_pipeline
from ..services.llm_client import LLMClient
from ..services.news_providers import get_news_provider

configure_logging()
logger = get_logger(__name__)


async def _run_batch(query: str, page_size: int, language: str, provider_name: str | None) -> dict:
    provider = get_news_provider(provider_name)
    if provider is None:
        return {"error": "external_news_unavailable", "processed": 0, "deduplicated": 0}

    articles = await provider.fetch(query, page_size=page_size, language=language)
    pipeline = build_pipeline(LLMClient())

    processed: list[str] = []
    dedup: list[str] = []
    failed = 0

    for raw in articles:
        if not raw.title or not raw.content:
            continue
        session: AsyncSession = AsyncSessionLocal()
        try:
            state = await pipeline.ainvoke(
                {
                    "session": session,
                    "article": {
                        "title": raw.title,
                        "content": raw.content,
                        "source": raw.source,
                        "url": raw.url,
                        "author": raw.author,
                        "language": raw.language or "en",
                        "published_at": raw.published_at,
                        "provider": raw.provider,
                    },
                }
            )
            await session.commit()
            (dedup if state.get("deduplicated") else processed).append(state["article_id"])
        except Exception as exc:  # noqa: BLE001
            await session.rollback()
            failed += 1
            logger.warning("worker_article_failed", error_type=type(exc).__name__)
        finally:
            await session.close()

    return {
        "provider": provider.name,
        "fetched": len(articles),
        "processed": processed,
        "deduplicated": dedup,
        "failed": failed,
    }


def fetch_and_process_news(
    query: str,
    page_size: int = 10,
    language: str = "en",
    provider_name: str | None = None,
) -> dict[str, Any]:
    """RQ entry point (synchronous). Runs the async batch inside a new loop."""
    return asyncio.run(_run_batch(query, page_size, language, provider_name))
