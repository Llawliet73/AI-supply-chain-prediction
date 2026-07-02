"""Centralized exception handling.

Every error returns the canonical envelope:
    {"success": false, "error": {"code": "...", "message": "...", "details": {}}}

Internal exceptions are never leaked to the client (no stack traces, no SQL
error strings). The original exception is logged with the request id so it's
still debuggable.
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from ..agents.base import AgentError
from ..config.logging import get_logger
from ..services.llm_client import LLMError
from ..services.news_providers.base import NewsProviderError

logger = get_logger(__name__)


def _err(code: str, message: str, details: dict | None = None, status_code: int = 400) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "error": {"code": code, "message": message, "details": details or {}},
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def _http_exc(request: Request, exc: HTTPException) -> JSONResponse:  # noqa: ARG001
        detail = exc.detail
        if isinstance(detail, dict) and "code" in detail:
            code = detail.get("code", "http_error")
            message = detail.get("message", "Request failed")
            details = detail.get("details", {})
        else:
            code = f"http_{exc.status_code}"
            message = str(detail) if detail else "Request failed"
            details = {}
        return _err(code, message, details, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _validation_exc(request: Request, exc: RequestValidationError) -> JSONResponse:  # noqa: ARG001
        # Only surface field paths + brief messages — never echo the raw input back.
        compact = [
            {"loc": ".".join(str(p) for p in e.get("loc", [])), "msg": e.get("msg", "")}
            for e in exc.errors()[:20]
        ]
        return _err(
            "validation_error",
            "Request payload failed validation",
            {"errors": compact},
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    @app.exception_handler(RateLimitExceeded)
    async def _rate_limited(request: Request, exc: RateLimitExceeded) -> JSONResponse:  # noqa: ARG001
        return _err(
            "rate_limited",
            "Too many requests. Please slow down.",
            {"limit": str(exc.detail)},
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    @app.exception_handler(AgentError)
    async def _agent_exc(request: Request, exc: AgentError) -> JSONResponse:  # noqa: ARG001
        return _err("agent_error", str(exc), status_code=status.HTTP_400_BAD_REQUEST)

    @app.exception_handler(LLMError)
    async def _llm_exc(request: Request, exc: LLMError) -> JSONResponse:  # noqa: ARG001
        logger.error("llm_error", error=str(exc))
        return _err(
            "llm_unavailable",
            "LLM service is currently unavailable. Please retry shortly.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    @app.exception_handler(NewsProviderError)
    async def _news_exc(request: Request, exc: NewsProviderError) -> JSONResponse:  # noqa: ARG001
        # Never expose the underlying provider error string verbatim.
        logger.warning("news_provider_error", error=str(exc))
        return _err(
            "news_provider_unavailable",
            "External news provider is unavailable. Manual ingestion still works.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    @app.exception_handler(IntegrityError)
    async def _integrity_exc(request: Request, exc: IntegrityError) -> JSONResponse:  # noqa: ARG001
        logger.warning("db_integrity_error", error=type(exc).__name__)
        return _err(
            "conflict",
            "The request conflicts with the current state.",
            status_code=status.HTTP_409_CONFLICT,
        )

    @app.exception_handler(SQLAlchemyError)
    async def _db_exc(request: Request, exc: SQLAlchemyError) -> JSONResponse:  # noqa: ARG001
        logger.error("db_error", error_type=type(exc).__name__)
        return _err(
            "database_error",
            "A database error occurred.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:  # noqa: ARG001
        # Generic fallback — do NOT leak internal details.
        logger.exception("unhandled_exception", error_type=type(exc).__name__)
        return _err(
            "internal_error",
            "An unexpected error occurred.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
