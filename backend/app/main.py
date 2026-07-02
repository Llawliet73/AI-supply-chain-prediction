"""FastAPI application factory.

This builds the application, registers middlewares, exception handlers, the
v1 API router, and runs startup tasks (DB bootstrap + admin seed).
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi.middleware import SlowAPIMiddleware

from .api.v1.router import api_v1_router
from .config.logging import configure_logging, get_logger
from .config.settings import settings
from .db.base import Base
from .db.seed import seed_admin
from .db.session import AsyncSessionLocal, async_engine
from .middleware.exception_handler import register_exception_handlers
from .middleware.rate_limit import limiter
from .middleware.request_id import RequestIDMiddleware, SecurityHeadersMiddleware
from .services.cache import cache_close

configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Startup + shutdown hooks."""
    logger.info(
        "app_starting",
        app=settings.APP_NAME,
        version=settings.APP_VERSION,
        env=settings.ENVIRONMENT,
    )
    # Ensure pgvector + schema exist. Alembic is preferred in production; this
    # bootstrap keeps local development friction-free.
    async with async_engine.begin() as conn:
        # Idempotent – noop if extension already present.
        await conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector;")
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        await seed_admin(session)

    logger.info("app_ready")
    try:
        yield
    finally:
        await cache_close()
        await async_engine.dispose()
        logger.info("app_stopped")


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # ----- middlewares (added in reverse execution order) -----
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["x-request-id"],
    )
    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestIDMiddleware)

    # ----- rate limiter wiring -----
    app.state.limiter = limiter

    # ----- exception handlers -----
    register_exception_handlers(app)

    # ----- routers -----
    app.include_router(api_v1_router)

    @app.get("/", include_in_schema=False)
    async def _root():
        return {
            "app": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "docs": "/docs",
            "api": "/api/v1",
        }

    return app


app = create_app()
