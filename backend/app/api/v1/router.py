"""v1 API router – aggregates all v1 sub-routers."""
from fastapi import APIRouter

from .agents_stats import router as agents_router
from .alerts import router as alerts_router
from .analytics import router as analytics_router
from .auth import router as auth_router
from .events import router as events_router
from .health import router as health_router
from .jobs import router as jobs_router
from .news import router as news_router
from .settings import router as settings_router

api_v1_router = APIRouter(prefix="/api/v1")
for r in (health_router, auth_router, news_router, alerts_router, events_router,
          jobs_router, analytics_router, agents_router, settings_router):
    api_v1_router.include_router(r)
