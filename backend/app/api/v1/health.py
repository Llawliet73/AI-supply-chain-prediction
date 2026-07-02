"""Health probe – verifies app, DB and Redis are reachable."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ...config.settings import settings
from ...db.session import get_db
from ...schemas.news import HealthResponse
from ...services.cache import get_redis

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health(session: AsyncSession = Depends(get_db)) -> HealthResponse:
    checks: dict[str, str] = {}
    overall = "ok"

    try:
        await session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["database"] = f"error: {type(exc).__name__}"
        overall = "degraded"

    try:
        pong = await get_redis().ping()
        checks["redis"] = "ok" if pong else "error"
        if not pong:
            overall = "degraded"
    except Exception as exc:  # noqa: BLE001
        checks["redis"] = f"error: {type(exc).__name__}"
        overall = "degraded"

    return HealthResponse(
        status=overall,  # type: ignore[arg-type]
        app=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
        checks=checks,
    )
