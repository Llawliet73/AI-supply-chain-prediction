"""Abstract base class for news providers.

Add a new provider by subclassing `NewsProvider` and registering it in
`get_news_provider`. The rest of the pipeline is provider-agnostic.
"""
from __future__ import annotations

import abc
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class RawArticle:
    """Provider-agnostic article DTO returned by `NewsProvider.fetch`."""

    title: str
    content: str
    source: str | None = None
    url: str | None = None
    author: str | None = None
    language: str | None = "en"
    published_at: datetime | None = None
    provider: str = "unknown"
    extra: dict = field(default_factory=dict)


class NewsProviderError(RuntimeError):
    """Wraps any transport / quota / auth error from an external news API."""


class NewsProvider(abc.ABC):
    name: str = "base"

    @abc.abstractmethod
    async def fetch(self, query: str, *, page_size: int = 10, language: str = "en") -> list[RawArticle]:
        """Return a list of `RawArticle` for the given query."""

    @abc.abstractmethod
    def is_configured(self) -> bool:
        """Return True iff the provider has all required credentials."""
