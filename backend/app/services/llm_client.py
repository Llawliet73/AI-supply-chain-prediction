"""LLM client abstraction.

Wraps the Emergent universal LLM library so that all four agents share a
single dependency-injectable surface. Provider/model can be swapped via env
(`LLM_PROVIDER`, `LLM_MODEL`) without touching agent code — the same goal as
LiteLLM, achieved via emergentintegrations (multi-provider out of the box).

* `complete_json` returns parsed JSON or raises `LLMError`.
* Built-in retries with exponential backoff for transient failures.
* Redis-backed response memoization keyed by `(provider, model, prompt_hash)`.
"""
from __future__ import annotations

import asyncio
import json
import re
import uuid
from typing import Any

from emergentintegrations.llm.chat import LlmChat, UserMessage

from ..config.logging import get_logger
from ..config.settings import settings
from ..utils.hashing import sha256_hex
from .cache import cache_get_json, cache_set_json

logger = get_logger(__name__)


class LLMError(RuntimeError):
    """Raised when the LLM call ultimately fails after retries."""


_JSON_BLOCK_RE = re.compile(r"\{[\s\S]*\}|\[[\s\S]*\]")


def _extract_json(text: str) -> Any:
    """Best-effort extraction of a JSON object/array from LLM output."""
    text = text.strip()
    # Strip ```json fences if present.
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = _JSON_BLOCK_RE.search(text)
        if not m:
            raise
        return json.loads(m.group(0))


class LLMClient:
    """Thin async wrapper around emergentintegrations' LlmChat."""

    def __init__(
        self,
        provider: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
    ) -> None:
        self.provider = provider or settings.LLM_PROVIDER
        self.model = model or settings.LLM_MODEL
        self.api_key = api_key or settings.EMERGENT_LLM_KEY or ""
        if not self.api_key:
            logger.warning("llm_no_api_key", provider=self.provider)

    async def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        max_retries: int = 3,
        cache_ttl: int = 24 * 3600,
    ) -> Any:
        """Run an LLM completion and return parsed JSON.

        Includes:
        * Redis memoization (skips identical follow-up calls).
        * Exponential backoff retries on transient failures.
        * Structured logging of every attempt.
        """
        if not self.api_key:
            raise LLMError("LLM API key not configured")

        cache_key = "llm:" + sha256_hex(self.provider, self.model, system_prompt, user_prompt)
        cached = await cache_get_json(cache_key)
        if cached is not None:
            logger.info("llm_cache_hit", provider=self.provider, model=self.model)
            return cached

        last_exc: Exception | None = None
        for attempt in range(1, max_retries + 1):
            try:
                chat = LlmChat(
                    api_key=self.api_key,
                    session_id=f"agent-{uuid.uuid4()}",
                    system_message=system_prompt,
                ).with_model(self.provider, self.model)
                reply = await chat.send_message(UserMessage(text=user_prompt))
                text = reply if isinstance(reply, str) else getattr(reply, "content", str(reply))
                parsed = _extract_json(text)
                await cache_set_json(cache_key, parsed, ttl_seconds=cache_ttl)
                logger.info(
                    "llm_call_ok",
                    provider=self.provider,
                    model=self.model,
                    attempt=attempt,
                )
                return parsed
            except Exception as exc:  # noqa: BLE001 – we want broad capture + retry
                last_exc = exc
                # Defensive: never log raw API keys or full prompts.
                logger.warning(
                    "llm_call_failed",
                    provider=self.provider,
                    model=self.model,
                    attempt=attempt,
                    error=type(exc).__name__,
                )
                if attempt < max_retries:
                    await asyncio.sleep(2 ** (attempt - 1))

        raise LLMError(f"LLM call failed after {max_retries} attempts: {last_exc}")


def get_llm_client() -> LLMClient:
    """FastAPI dependency-injection factory."""
    return LLMClient()
