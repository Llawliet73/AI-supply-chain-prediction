"""Redis-backed cache helper.

Used for:
* LLM response memoization (per content hash + prompt key).
* Deduping recently-seen articles.
"""
from __future__ import annotations

import json
from typing import Any

import redis.asyncio as aioredis

from ..config.logging import get_logger
from ..config.settings import settings

logger = get_logger(__name__)

_redis: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    """Lazily-initialized Redis singleton."""
    global _redis
    if _redis is None:
        _redis = aioredis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_timeout=2.0,
            socket_connect_timeout=2.0,
        )
    return _redis


async def cache_get_json(key: str) -> Any | None:
    """Safe JSON cache get. Returns None on any error (cache is best-effort)."""
    try:
        raw = await get_redis().get(key)
        return json.loads(raw) if raw else None
    except Exception as exc:  # pragma: no cover – cache must never break the pipeline
        logger.warning("cache_get_failed", key=key, error=str(exc))
        return None


async def cache_set_json(key: str, value: Any, ttl_seconds: int = 3600) -> None:
    try:
        await get_redis().set(key, json.dumps(value), ex=ttl_seconds)
    except Exception as exc:  # pragma: no cover
        logger.warning("cache_set_failed", key=key, error=str(exc))


async def cache_close() -> None:
    global _redis
    if _redis is not None:
        try:
            await _redis.close()
        finally:
            _redis = None
