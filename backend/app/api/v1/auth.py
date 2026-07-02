"""Auth endpoints: register + login.

Rate limiting is enforced globally by `SlowAPIMiddleware` using the
`RATE_LIMIT_ANON` / `RATE_LIMIT_AUTH` env vars.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.session import get_db
from ...schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut
from ...schemas.common import SuccessResponse
from ...services.auth_service import (
    authenticate_user,
    issue_token_for_user,
    register_user,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=SuccessResponse[UserOut], status_code=201)
async def register(
    payload: RegisterRequest,
    session: AsyncSession = Depends(get_db),
) -> SuccessResponse[UserOut]:
    user = await register_user(session, payload.email, payload.password, payload.full_name)
    return SuccessResponse(
        data=UserOut(
            id=str(user.id),
            email=user.email,
            full_name=user.full_name,
            is_admin=user.is_admin,
        )
    )


@router.post("/login", response_model=SuccessResponse[TokenResponse])
async def login(
    payload: LoginRequest,
    session: AsyncSession = Depends(get_db),
) -> SuccessResponse[TokenResponse]:
    user = await authenticate_user(session, payload.email, payload.password)
    token, ttl_seconds = issue_token_for_user(user)
    return SuccessResponse(
        data=TokenResponse(access_token=token, expires_in=ttl_seconds)
    )
