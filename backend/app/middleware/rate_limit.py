"""SlowAPI rate limiter, keyed by user id when authenticated, else by IP."""
from __future__ import annotations

from fastapi import Request
from slowapi import Limiter

from ..config.settings import settings


def _identity_key(request: Request) -> str:
    """Use the authenticated user id when available, else the client IP.

    The auth dependency stashes the user on `request.state.user` for routes
    that depend on it; for anon routes we fall back to IP.
    """
    user = getattr(request.state, "user", None)
    if user is not None and getattr(user, "id", None):
        return f"user:{user.id}"
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return f"ip:{fwd.split(',')[0].strip()}"
    return f"ip:{request.client.host if request.client else 'unknown'}"


limiter = Limiter(
    key_func=_identity_key,
    default_limits=[settings.RATE_LIMIT_ANON],
    headers_enabled=True,
)
