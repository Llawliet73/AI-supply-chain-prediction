"""Schemas for alert transitions + similar-event responses + jobs."""
from __future__ import annotations

from datetime import datetime

from pydantic import Field

from ..db.models import AlertStatusEnum
from .common import StrictModel
from .news import EventOut


class AlertStatusUpdate(StrictModel):
    status: AlertStatusEnum


class SimilarEventOut(StrictModel):
    event: EventOut
    similarity: float = Field(ge=0.0, le=1.0)


class JobEnqueuedResponse(StrictModel):
    job_id: str
    status: str
    enqueued_at: datetime


class JobStatusResponse(StrictModel):
    job_id: str
    status: str
    result: dict | None = None
    error: str | None = None
