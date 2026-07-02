"""News + event + risk + mitigation Pydantic schemas (V2, strict)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, HttpUrl, field_validator

from ..db.models import (
    AlertStatusEnum,
    EventTypeEnum,
    PriorityEnum,
    SeverityEnum,
)
from .common import StrictModel


# ---------- ingest
class IngestNewsRequest(StrictModel):
    title: str = Field(min_length=3, max_length=512)
    content: str = Field(min_length=10, max_length=20000)
    source: str | None = Field(default=None, max_length=255)
    url: HttpUrl | None = None
    author: str | None = Field(default=None, max_length=255)
    language: str | None = Field(default="en", max_length=8)
    published_at: datetime | None = None
    provider: str = Field(default="manual", max_length=64)

    @field_validator("title", "content")
    @classmethod
    def _no_control_chars(cls, v: str) -> str:
        return "".join(ch for ch in v if ch.isprintable() or ch in ("\n", "\t"))


class FetchExternalNewsRequest(StrictModel):
    query: str = Field(default="supply chain disruption", min_length=2, max_length=256)
    page_size: int = Field(default=10, ge=1, le=50)
    language: str = Field(default="en", max_length=8)


# ---------- events
class EventOut(StrictModel):
    id: str
    article_id: str
    country: str | None
    industry: str | None
    event_type: EventTypeEnum
    severity: SeverityEnum
    confidence: float
    summary: str
    created_at: datetime


# ---------- predict
class PredictRiskRequest(StrictModel):
    article_id: str | None = None
    event_id: str | None = None
    auto_mitigate: bool = True

    @field_validator("event_id", "article_id")
    @classmethod
    def _uuid_format(cls, v: str | None) -> str | None:
        if v is None:
            return v
        import uuid as _u

        _u.UUID(v)  # raises ValueError if invalid
        return v


class RiskPredictionOut(StrictModel):
    id: str
    event_id: str
    disruption_probability: float
    downstream_impact: str
    reasoning: str
    confidence: float
    model: str | None
    created_at: datetime


class MitigationPlanOut(StrictModel):
    id: str
    prediction_id: str
    strategies: list[str]
    inventory_actions: list[str]
    supplier_alternatives: list[str]
    recovery_days_estimate: int
    priority: PriorityEnum
    created_at: datetime


class PredictRiskResponse(StrictModel):
    article_id: str
    events: list[EventOut]
    predictions: list[RiskPredictionOut]
    mitigations: list[MitigationPlanOut]


# ---------- alerts
class AlertOut(StrictModel):
    id: str
    event_id: str
    prediction_id: str | None
    headline: str
    severity: SeverityEnum
    status: AlertStatusEnum
    created_at: datetime


class AlertFilter(StrictModel):
    severity: SeverityEnum | None = None
    status: AlertStatusEnum | None = None
    country: str | None = None
    industry: str | None = None
    page: int = Field(default=1, ge=1, le=10000)
    page_size: int = Field(default=20, ge=1, le=100)


# ---------- health
class HealthResponse(StrictModel):
    status: Literal["ok", "degraded"]
    app: str
    version: str
    environment: str
    checks: dict[str, str]
