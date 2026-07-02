"""Centralized application configuration.

All runtime configuration is loaded from environment variables (12-factor).
Secrets are never hardcoded. Values are validated by Pydantic on startup so
missing/invalid configuration fails fast instead of leaking at request time.
"""
from __future__ import annotations

import os
from functools import lru_cache
from typing import List, Literal

from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Load .env once at import time (idempotent).
load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))


class Settings(BaseSettings):
    """Strict, validated application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---- Core ----
    APP_NAME: str = "AI Supply Chain Predictor"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"

    # ---- Database ----
    DATABASE_URL: str
    DATABASE_URL_SYNC: str

    # ---- Redis ----
    REDIS_URL: str = "redis://localhost:6379/0"

    # ---- Security ----
    SECRET_KEY: str = Field(min_length=32)
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    JWT_ALGORITHM: str = "HS256"

    # ---- Admin seed (dev only) ----
    ADMIN_EMAIL: str = "admin@example.com"
    ADMIN_PASSWORD: str = "ChangeMe123!"

    # ---- News providers ----
    NEWS_PROVIDER: str = "newsapi"
    NEWS_API_KEY: str | None = None
    GNEWS_API_KEY: str | None = None
    # Comma-separated list of RSS/Atom feed URLs.
    RSS_FEEDS: str | None = None

    # ---- Slack (opt-in) ----
    SLACK_WEBHOOK_URL: str | None = None
    SLACK_ALERT_MIN_SEVERITY: str = "high"
    EMAIL_PROVIDER: str | None = None

    # ---- LLM ----
    EMERGENT_LLM_KEY: str | None = None
    LLM_PROVIDER: Literal["openai", "anthropic", "gemini"] = "anthropic"
    LLM_MODEL: str = "claude-sonnet-4-5-20250929"

    # ---- Rate limiting ----
    RATE_LIMIT_ANON: str = "30/minute"
    RATE_LIMIT_AUTH: str = "120/minute"

    # ---- Logging ----
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = True

    # ---- CORS ----
    CORS_ORIGINS: str = "*"

    @field_validator("SECRET_KEY")
    @classmethod
    def _secret_key_must_be_strong(cls, v: str) -> str:
        # Fail fast: the JWT signing key must be long enough to resist brute force.
        if not v or len(v) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters long")
        return v

    @property
    def cors_origins_list(self) -> List[str]:
        if self.CORS_ORIGINS.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def is_development(self) -> bool:
        return self.ENVIRONMENT == "development"


@lru_cache
def _load_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


settings: Settings = _load_settings()
