"""Lightweight deterministic text embedding.

The `events.embedding` column uses `pgvector(384)`. To avoid pulling in heavy
ML deps (torch, sentence-transformers) for a resume-quality backend, we use
a **hashing bag-of-words** embedding:
* Tokenize (unicode, lowercased, alnum-only).
* Hash each token into one of 384 buckets.
* Weight by token frequency.
* L2-normalize so cosine ≡ dot product.

It is fully deterministic, dependency-free, ~O(n_tokens) fast, and is a good
enough baseline for clustering related supply-chain events. Swap in
`sentence-transformers` or `text-embedding-3-small` later without changing
the DB column or the clustering API.
"""
from __future__ import annotations

import hashlib
import math
import re

EMBEDDING_DIM = 384
_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")


def _bucket(token: str) -> int:
    # Stable, uniform-ish hash → [0, EMBEDDING_DIM).
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=4).digest()
    return int.from_bytes(digest, "big") % EMBEDDING_DIM


def embed_text(text: str) -> list[float]:
    """Return a fixed-length L2-normalized embedding for `text`."""
    if not text:
        return [0.0] * EMBEDDING_DIM
    tokens = _TOKEN_RE.findall(text.lower())
    if not tokens:
        return [0.0] * EMBEDDING_DIM

    vec = [0.0] * EMBEDDING_DIM
    for tok in tokens:
        vec[_bucket(tok)] += 1.0

    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return vec
    return [v / norm for v in vec]
