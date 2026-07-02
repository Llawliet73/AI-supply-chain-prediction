"""News provider registry.

`get_news_provider()` returns the configured provider, or `None` when the
provider is unavailable (so the application keeps working with manual ingest).
"""
from __future__ import annotations

from ...config.logging import get_logger
from ...config.settings import settings
from .base import NewsProvider, NewsProviderError, RawArticle
from .newsapi_provider import NewsAPIProvider

logger = get_logger(__name__)

# Register additional providers (gnews, mediastack, rss, …) here.
_REGISTRY: dict[str, type[NewsProvider]] = {
    "newsapi": NewsAPIProvider,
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


__all__ = ["get_news_provider", "NewsProvider", "NewsProviderError", "RawArticle"]
