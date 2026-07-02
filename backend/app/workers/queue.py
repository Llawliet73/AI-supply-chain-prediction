"""RQ queue helpers.

We use RQ on top of the existing Redis instance for background jobs (async
external news ingestion). RQ is deliberately lightweight — no broker to
operate beyond Redis itself — and integrates cleanly with the SlowAPI /
FastAPI stack.
"""
from __future__ import annotations

from functools import lru_cache

import redis
from rq import Queue

from ..config.settings import settings

QUEUE_NAME = "supply_chain_jobs"


@lru_cache
def get_sync_redis() -> redis.Redis:
    """Sync Redis connection – RQ requires blocking Redis."""
    return redis.from_url(settings.REDIS_URL)


@lru_cache
def get_queue() -> Queue:
    return Queue(QUEUE_NAME, connection=get_sync_redis(), default_timeout=600)
