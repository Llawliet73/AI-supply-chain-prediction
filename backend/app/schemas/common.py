"""Common envelope schemas used across the API."""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class StrictModel(BaseModel):
    """Base Pydantic model with strict defaults: unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class APIError(StrictModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(StrictModel):
    success: bool = False
    error: APIError


class SuccessResponse(StrictModel, Generic[T]):
    success: bool = True
    data: T


class PaginatedResponse(StrictModel, Generic[T]):
    success: bool = True
    data: list[T]
    page: int
    page_size: int
    total: int
