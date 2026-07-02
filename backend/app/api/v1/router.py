"""v1 API router – aggregates all v1 sub-routers."""
from fastapi import APIRouter

from .alerts import router as alerts_router
from .auth import router as auth_router
from .events import router as events_router
from .health import router as health_router
from .jobs import router as jobs_router
from .news import router as news_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(news_router)
api_v1_router.include_router(alerts_router)
api_v1_router.include_router(events_router)
api_v1_router.include_router(jobs_router)
