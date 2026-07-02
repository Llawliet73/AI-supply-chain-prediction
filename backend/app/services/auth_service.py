"""Auth service: registration, login, JWT verification."""
from __future__ import annotations

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config.logging import get_logger
from ..config.settings import settings
from ..db.models import User
from ..db.session import get_db
from ..utils.security import (
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)

logger = get_logger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)


class AuthError(HTTPException):
    """Standardized 401 with our error envelope code."""

    def __init__(self, message: str = "Invalid credentials") -> None:
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "auth_invalid", "message": message},
            headers={"WWW-Authenticate": "Bearer"},
        )


async def register_user(
    session: AsyncSession, email: str, password: str, full_name: str | None
) -> User:
    email = email.strip().lower()
    existing = await session.execute(select(User).where(User.email == email))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "user_exists", "message": "Email already registered"},
        )
    user = User(
        email=email,
        hashed_password=hash_password(password),
        full_name=full_name,
        is_active=True,
        is_admin=False,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    logger.info("user_registered", user_id=str(user.id))
    return user


async def authenticate_user(session: AsyncSession, email: str, password: str) -> User:
    email = email.strip().lower()
    result = await session.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    # Always verify against a dummy hash to mitigate user-enumeration via timing.
    if user is None:
        # Constant-time decoy verification.
        verify_password(password, "$2b$12$" + "a" * 53)
        raise AuthError()
    if not user.is_active or not verify_password(password, user.hashed_password):
        raise AuthError()
    return user


def issue_token_for_user(user: User) -> tuple[str, int]:
    token = create_access_token(
        subject=str(user.id),
        extra_claims={"email": user.email, "is_admin": user.is_admin},
    )
    return token, settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthError("Missing or invalid Authorization header")
    try:
        payload = decode_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise AuthError("Token expired")
    except jwt.PyJWTError:
        raise AuthError("Invalid token")
    user_id = payload.get("sub")
    if not user_id:
        raise AuthError("Invalid token payload")
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise AuthError("User not found or inactive")
    return user
