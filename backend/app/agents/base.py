"""Base agent abstraction.

Every agent has a single responsibility and a standard `run` signature so the
orchestrator can compose them deterministically.
"""
from __future__ import annotations

import abc
import time
from typing import Any

from ..config.logging import get_logger

logger = get_logger(__name__)


class AgentError(RuntimeError):
    """Domain error raised by agents on validation/processing failures."""


class BaseAgent(abc.ABC):
    """Single-responsibility async agent."""

    name: str = "base"

    @abc.abstractmethod
    async def _execute(self, ctx: dict[str, Any]) -> dict[str, Any]:
        """Subclasses implement the actual work. Receives + returns a context dict."""

    async def run(self, ctx: dict[str, Any]) -> dict[str, Any]:
        """Public entry point with structured logging + timing."""
        start = time.perf_counter()
        log = logger.bind(agent=self.name, request_id=ctx.get("request_id"))
        log.info("agent_start")
        try:
            out = await self._execute(ctx)
            log.info("agent_ok", duration_ms=int((time.perf_counter() - start) * 1000))
            return out
        except Exception as exc:
            log.error(
                "agent_failed",
                duration_ms=int((time.perf_counter() - start) * 1000),
                error_type=type(exc).__name__,
                error=str(exc)[:300],
            )
            raise
