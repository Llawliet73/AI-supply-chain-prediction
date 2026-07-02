"""Content hashing for article deduplication."""
from __future__ import annotations

import hashlib
import re

_WS_RE = re.compile(r"\s+")


def normalize_for_hash(*parts: str | None) -> str:
    """Lowercase + collapse whitespace so trivially-different copies hash the same."""
    joined = " ".join((p or "").strip() for p in parts)
    return _WS_RE.sub(" ", joined.lower()).strip()


def sha256_hex(*parts: str | None) -> str:
    """Stable SHA-256 of normalized parts."""
    return hashlib.sha256(normalize_for_hash(*parts).encode("utf-8")).hexdigest()
