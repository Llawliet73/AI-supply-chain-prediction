"""Authentication request/response schemas (Pydantic V2)."""
from __future__ import annotations

from pydantic import EmailStr, Field

from .common import StrictModel


class RegisterRequest(StrictModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)


class LoginRequest(StrictModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class TokenResponse(StrictModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(StrictModel):
    id: str
    email: EmailStr
    full_name: str | None
    is_admin: bool
