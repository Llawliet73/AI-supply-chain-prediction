"""Analytics endpoints: dashboard KPIs + timeseries data."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.models import (
    Alert, AlertStatusEnum, Event, MitigationPlan, NewsArticle,
    RiskPrediction, SeverityEnum, User,
)
from ...db.session import get_db
from ...schemas.common import SuccessResponse
from ...services.auth_service import get_current_user
from ...services.cache import get_redis

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary", response_model=SuccessResponse[dict])
async def summary(
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),  # noqa: ARG001
) -> SuccessResponse[dict]:
    now = datetime.now(timezone.utc)
    start_today = now.replace(hour=0, minute=0, second=0, microsecond=0)

    total_articles = (await session.execute(select(func.count(NewsArticle.id)))).scalar_one()
    today_articles = (await session.execute(
        select(func.count(NewsArticle.id)).where(NewsArticle.created_at >= start_today)
    )).scalar_one()
    events_detected = (await session.execute(select(func.count(Event.id)))).scalar_one()
    active_alerts = (await session.execute(
        select(func.count(Alert.id)).where(Alert.status == AlertStatusEnum.open)
    )).scalar_one()
    critical_alerts = (await session.execute(
        select(func.count(Alert.id)).where(
            Alert.status == AlertStatusEnum.open,
            Alert.severity == SeverityEnum.critical,
        )
    )).scalar_one()
    avg_risk = (await session.execute(
        select(func.avg(RiskPrediction.disruption_probability))
    )).scalar() or 0.0
    mitigations = (await session.execute(select(func.count(MitigationPlan.id)))).scalar_one()
    predictions = (await session.execute(select(func.count(RiskPrediction.id)))).scalar_one()

    success_rate = 1.0 if events_detected == 0 else min(1.0, predictions / max(events_detected, 1))

    # System health probe
    try:
        pong = await get_redis().ping()
    except Exception:
        pong = False

    return SuccessResponse(data={
        "total_articles": int(total_articles),
        "today_articles": int(today_articles),
        "events_detected": int(events_detected),
        "active_alerts": int(active_alerts),
        "critical_alerts": int(critical_alerts),
        "avg_risk_score": float(avg_risk),
        "mitigation_plans": int(mitigations),
        "predictions_generated": int(predictions),
        "processing_success_rate": float(success_rate),
        "system_health": {"database": "ok", "redis": "ok" if pong else "error"},
    })


@router.get("/timeseries", response_model=SuccessResponse[dict])
async def timeseries(
    days: int = Query(default=30, ge=1, le=365),
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),  # noqa: ARG001
) -> SuccessResponse[dict]:
    since = datetime.now(timezone.utc) - timedelta(days=days)

    # Alerts per day
    day = func.date_trunc("day", Alert.created_at)
    alerts_by_day = (await session.execute(
        select(day.label("d"), func.count(Alert.id))
        .where(Alert.created_at >= since)
        .group_by("d").order_by("d")
    )).all()

    # Severity breakdown
    sev_rows = (await session.execute(
        select(Alert.severity, func.count(Alert.id))
        .where(Alert.created_at >= since).group_by(Alert.severity)
    )).all()

    # Top countries / industries
    countries = (await session.execute(
        select(Event.country, func.count(Event.id))
        .where(Event.created_at >= since, Event.country.is_not(None))
        .group_by(Event.country).order_by(func.count(Event.id).desc()).limit(10)
    )).all()
    industries = (await session.execute(
        select(Event.industry, func.count(Event.id))
        .where(Event.created_at >= since, Event.industry.is_not(None))
        .group_by(Event.industry).order_by(func.count(Event.id).desc()).limit(10)
    )).all()

    # Avg risk score per day
    pday = func.date_trunc("day", RiskPrediction.created_at)
    risk_trend = (await session.execute(
        select(pday.label("d"), func.avg(RiskPrediction.disruption_probability))
        .where(RiskPrediction.created_at >= since)
        .group_by("d").order_by("d")
    )).all()

    return SuccessResponse(data={
        "alerts_over_time": [{"date": d.isoformat(), "count": int(c)} for d, c in alerts_by_day],
        "severity_breakdown": [{"severity": s.value, "count": int(c)} for s, c in sev_rows],
        "top_countries": [{"country": k, "count": int(c)} for k, c in countries],
        "top_industries": [{"industry": k, "count": int(c)} for k, c in industries],
        "risk_trend": [{"date": d.isoformat(), "avg_risk": float(v or 0)} for d, v in risk_trend],
    })
