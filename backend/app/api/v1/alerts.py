"""Supply alerts (paginated, filtered) endpoint."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.models import (
    Alert,
    AlertStatusEnum,
    Event,
    SeverityEnum,
    User,
)
from ...db.session import get_db
from ...schemas.common import PaginatedResponse
from ...schemas.news import AlertOut
from ...services.auth_service import get_current_user

router = APIRouter(tags=["alerts"])


@router.get("/supply-alerts", response_model=PaginatedResponse[AlertOut])
async def list_alerts(
    severity: SeverityEnum | None = Query(default=None),
    status: AlertStatusEnum | None = Query(default=None),
    country: str | None = Query(default=None, max_length=96),
    industry: str | None = Query(default=None, max_length=96),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),  # noqa: ARG001
) -> PaginatedResponse[AlertOut]:
    stmt = select(Alert).join(Event, Alert.event_id == Event.id)
    count_stmt = select(func.count(Alert.id)).join(Event, Alert.event_id == Event.id)

    if severity is not None:
        stmt = stmt.where(Alert.severity == severity)
        count_stmt = count_stmt.where(Alert.severity == severity)
    if status is not None:
        stmt = stmt.where(Alert.status == status)
        count_stmt = count_stmt.where(Alert.status == status)
    if country:
        stmt = stmt.where(Event.country == country)
        count_stmt = count_stmt.where(Event.country == country)
    if industry:
        stmt = stmt.where(Event.industry == industry)
        count_stmt = count_stmt.where(Event.industry == industry)

    stmt = stmt.order_by(Alert.created_at.desc()).offset((page - 1) * page_size).limit(page_size)

    rows = (await session.execute(stmt)).scalars().all()
    total = (await session.execute(count_stmt)).scalar_one()

    return PaginatedResponse[AlertOut](
        data=[
            AlertOut(
                id=str(a.id),
                event_id=str(a.event_id),
                prediction_id=str(a.prediction_id) if a.prediction_id else None,
                headline=a.headline,
                severity=a.severity,
                status=a.status,
                created_at=a.created_at,
            )
            for a in rows
        ],
        page=page,
        page_size=page_size,
        total=total,
    )
