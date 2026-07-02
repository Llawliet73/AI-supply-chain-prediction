"""Agent 1 – News Ingestion.

Responsibilities:
* Validate input (delegated to Pydantic schemas, double-checked here).
* Normalize the article (trim, collapse whitespace, lowercase language).
* Compute the content hash and short-circuit on duplicate.
* Persist the article to PostgreSQL.

This agent does **no** LLM work and **no** external IO beyond the database.
"""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import NewsArticle
from ..utils.hashing import sha256_hex
from .base import AgentError, BaseAgent


class NewsIngestionAgent(BaseAgent):
    name = "news_ingestion"

    async def _execute(self, ctx: dict[str, Any]) -> dict[str, Any]:
        session: AsyncSession = ctx["session"]
        payload: dict[str, Any] = ctx["article"]

        title = (payload.get("title") or "").strip()
        content = (payload.get("content") or "").strip()
        if len(title) < 3:
            raise AgentError("article title is too short")
        if len(content) < 10:
            raise AgentError("article content is too short")

        content_hash = sha256_hex(title, content)

        existing = await session.execute(
            select(NewsArticle).where(NewsArticle.content_hash == content_hash)
        )
        article = existing.scalar_one_or_none()
        if article is not None:
            ctx["article_id"] = str(article.id)
            ctx["deduplicated"] = True
            return ctx

        url_val = payload.get("url")
        # Pydantic HttpUrl serializes to a `Url` object; coerce to string for storage.
        if url_val is not None and not isinstance(url_val, str):
            url_val = str(url_val)

        article = NewsArticle(
            id=uuid.uuid4(),
            content_hash=content_hash,
            title=title[:512],
            content=content,
            source=(payload.get("source") or None),
            url=url_val,
            author=payload.get("author"),
            language=(payload.get("language") or "en")[:8].lower(),
            published_at=payload.get("published_at"),
            provider=payload.get("provider") or "manual",
            ingested_by=ctx.get("user_id"),
        )
        session.add(article)
        await session.flush()
        ctx["article_id"] = str(article.id)
        ctx["deduplicated"] = False
        return ctx
