"""News provider registry.

`get_news_provider()` returns the configured provider (or None so the manual
ingest endpoint keeps working). New providers register themselves in
`_REGISTRY`; the rest of the pipeline is provider-agnostic.
"""
from __future__ import annotations

from ...config.logging import get_logger
from ...config.settings import settings
from .base import NewsProvider, NewsProviderError, RawArticle
from .gnews_provider import GNewsProvider
from .newsapi_provider import NewsAPIProvider
from .rss_provider import RSSProvider

logger = get_logger(__name__)

_REGISTRY: dict[str, type[NewsProvider]] = {
    "newsapi": NewsAPIProvider,
    "gnews": GNewsProvider,
    "rss": RSSProvider,
}


def get_news_provider(name: str | None = None) -> NewsProvider | None:
    key = (name or settings.NEWS_PROVIDER or "").strip().lower()
    provider_cls = _REGISTRY.get(key)
    if provider_cls is None:
        logger.warning("news_provider_unknown", requested=key)
        return None
    provider = provider_cls()
    if not provider.is_configured():
        logger.warning("news_provider_unconfigured", provider=key)
        return None
    return provider


def list_available_providers() -> list[str]:
    """Return the names of providers that have valid configuration."""
    available: list[str] = []
    for name, cls in _REGISTRY.items():
        try:
            if cls().is_configured():
                available.append(name)
        except Exception:  # noqa: BLE001
            continue
    return available


__all__ = [
    "get_news_provider",
    "list_available_providers",
    "NewsProvider",
    "NewsProviderError",
    "RawArticle",
]
