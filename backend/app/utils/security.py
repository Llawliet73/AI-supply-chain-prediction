"""Password hashing + JWT helpers.

* `bcrypt` for password hashing (CPU-hard, salted, industry standard).
* `PyJWT` for short-lived access tokens (HS256).

NOTE: We deliberately keep this layer thin so the auth playbook integration
remains the single source of truth.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from ..config.settings import settings


# ------------------------------------------------------------------ passwords
def hash_password(password: str) -> str:
    """Bcrypt-hash a plaintext password. Returns a UTF-8 string."""
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long")
    # bcrypt has a 72-byte max input; truncate defensively.
    pwd_bytes = password.encode("utf-8")[:72]
    return bcrypt.hashpw(pwd_bytes, bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    """Constant-time bcrypt verification."""
    try:
        return bcrypt.checkpw(password.encode("utf-8")[:72], hashed.encode("utf-8"))
    except (ValueError, TypeError):
        # Malformed hash – treat as auth failure, never raise.
        return False


# ------------------------------------------------------------------ JWT
def create_access_token(subject: str, extra_claims: dict[str, Any] | None = None) -> str:
    """Issue a short-lived JWT access token signed with SECRET_KEY."""
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)).timestamp()),
        "jti": secrets.token_urlsafe(16),
        "type": "access",
    }
    if extra_claims:
        # We never allow callers to overwrite reserved claims.
        for reserved in ("sub", "iat", "exp", "jti", "type"):
            extra_claims.pop(reserved, None)
        payload.update(extra_claims)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict[str, Any]:
    """Decode + validate a JWT. Raises `jwt.PyJWTError` on failure."""
    return jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        options={"require": ["exp", "iat", "sub"]},
    )
