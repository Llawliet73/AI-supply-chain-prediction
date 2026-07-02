"""SQLAlchemy ORM models for the AI Supply Chain Disruption Predictor.

Design:
* UUID primary keys everywhere (no integer enumeration leakage).
* `content_hash` is unique on `news_articles` to dedupe at the storage layer.
* All FKs cascade on delete where appropriate so deleting an article wipes its
  derived analyses without orphans.
* pgvector is enabled — `events.embedding` can be used for semantic clustering.
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, TimestampMixin, UUIDPKMixin


# --------------------------------------------------------------------------- enums
class SeverityEnum(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class EventTypeEnum(str, enum.Enum):
    natural_disaster = "natural_disaster"
    geopolitical = "geopolitical"
    pandemic = "pandemic"
    cyberattack = "cyberattack"
    labor_strike = "labor_strike"
    logistics_failure = "logistics_failure"
    regulatory = "regulatory"
    supplier_bankruptcy = "supplier_bankruptcy"
    other = "other"


class AlertStatusEnum(str, enum.Enum):
    open = "open"
    acknowledged = "acknowledged"
    resolved = "resolved"
    dismissed = "dismissed"


class PriorityEnum(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"
    urgent = "urgent"


# --------------------------------------------------------------------------- users
class User(UUIDPKMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# --------------------------------------------------------------------------- articles
class NewsArticle(UUIDPKMixin, TimestampMixin, Base):
    __tablename__ = "news_articles"

    # `content_hash` enforces dedup; SHA-256 hex == 64 chars.
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    source: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    author: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str | None] = mapped_column(String(8), default="en", nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    ingested_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    provider: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    events: Mapped[list["Event"]] = relationship(
        back_populates="article", cascade="all, delete-orphan", lazy="selectin"
    )

    __table_args__ = (Index("ix_articles_published_source", "published_at", "source"),)


# --------------------------------------------------------------------------- events
class Event(UUIDPKMixin, TimestampMixin, Base):
    __tablename__ = "events"

    article_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("news_articles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    country: Mapped[str | None] = mapped_column(String(96), nullable=True, index=True)
    industry: Mapped[str | None] = mapped_column(String(96), nullable=True, index=True)
    event_type: Mapped[EventTypeEnum] = mapped_column(
        Enum(EventTypeEnum, name="event_type_enum"), nullable=False, index=True
    )
    severity: Mapped[SeverityEnum] = mapped_column(
        Enum(SeverityEnum, name="severity_enum"), nullable=False, index=True
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    raw: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    # Optional pgvector embedding for future semantic clustering.
    embedding: Mapped[list[float] | None] = mapped_column(Vector(384), nullable=True)

    article: Mapped[NewsArticle] = relationship(back_populates="events")
    risk_predictions: Mapped[list["RiskPrediction"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", lazy="selectin"
    )


# --------------------------------------------------------------------------- predictions
class RiskPrediction(UUIDPKMixin, TimestampMixin, Base):
    __tablename__ = "risk_predictions"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    disruption_probability: Mapped[float] = mapped_column(Float, nullable=False)
    downstream_impact: Mapped[str] = mapped_column(Text, nullable=False)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    model: Mapped[str | None] = mapped_column(String(96), nullable=True)

    event: Mapped[Event] = relationship(back_populates="risk_predictions")
    mitigations: Mapped[list["MitigationPlan"]] = relationship(
        back_populates="prediction", cascade="all, delete-orphan", lazy="selectin"
    )


# --------------------------------------------------------------------------- mitigations
class MitigationPlan(UUIDPKMixin, TimestampMixin, Base):
    __tablename__ = "mitigation_plans"

    prediction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("risk_predictions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    strategies: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    inventory_actions: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    supplier_alternatives: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    recovery_days_estimate: Mapped[int] = mapped_column(Integer, nullable=False)
    priority: Mapped[PriorityEnum] = mapped_column(
        Enum(PriorityEnum, name="priority_enum"), nullable=False, index=True
    )

    prediction: Mapped[RiskPrediction] = relationship(back_populates="mitigations")


# --------------------------------------------------------------------------- alerts
class Alert(UUIDPKMixin, TimestampMixin, Base):
    __tablename__ = "alerts"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    prediction_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("risk_predictions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    headline: Mapped[str] = mapped_column(String(512), nullable=False)
    severity: Mapped[SeverityEnum] = mapped_column(
        Enum(SeverityEnum, name="severity_enum", create_type=False),
        nullable=False,
        index=True,
    )
    status: Mapped[AlertStatusEnum] = mapped_column(
        Enum(AlertStatusEnum, name="alert_status_enum"),
        default=AlertStatusEnum.open,
        nullable=False,
        index=True,
    )
    meta: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    __table_args__ = (
        UniqueConstraint("event_id", "prediction_id", name="uq_alert_event_prediction"),
        Index("ix_alerts_status_severity", "status", "severity"),
    )
