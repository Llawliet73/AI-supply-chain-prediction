"""Per-user notification preference API + model additions."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from pydantic import EmailStr
from sqlalchemy import Boolean, ForeignKey, String, select
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from ...db.base import Base, TimestampMixin, UUIDPKMixin
from ...db.session import get_db
from ...db.models import User
from ...schemas.common import StrictModel, SuccessResponse
from ...services.auth_service import get_current_user
from ...services.notifications import list_provider_status


class NotificationSettings(UUIDPKMixin, TimestampMixin, Base):
    __tablename__ = "notification_settings"
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
        unique=True, nullable=False, index=True,
    )
    slack_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    email_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    email_address: Mapped[str | None] = mapped_column(String(255), nullable=True)


class NotificationSettingsIn(StrictModel):
    slack_enabled: bool | None = None
    email_enabled: bool | None = None
    email_address: EmailStr | None = None


class NotificationSettingsOut(StrictModel):
    slack_enabled: bool
    email_enabled: bool
    email_address: str | None
    providers: list[dict]


router = APIRouter(prefix="/settings", tags=["settings"])


async def _get_or_create(session: AsyncSession, user: User) -> NotificationSettings:
    res = await session.execute(
        select(NotificationSettings).where(NotificationSettings.user_id == user.id)
    )
    row = res.scalar_one_or_none()
    if row is None:
        row = NotificationSettings(user_id=user.id)
        session.add(row)
        await session.commit()
        await session.refresh(row)
    return row


@router.get("/notifications", response_model=SuccessResponse[NotificationSettingsOut])
async def get_notifications(
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SuccessResponse[NotificationSettingsOut]:
    row = await _get_or_create(session, user)
    return SuccessResponse(data=NotificationSettingsOut(
        slack_enabled=row.slack_enabled,
        email_enabled=row.email_enabled,
        email_address=row.email_address,
        providers=list_provider_status(),
    ))


@router.put("/notifications", response_model=SuccessResponse[NotificationSettingsOut])
async def update_notifications(
    payload: NotificationSettingsIn,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SuccessResponse[NotificationSettingsOut]:
    row = await _get_or_create(session, user)
    if payload.slack_enabled is not None:
        row.slack_enabled = payload.slack_enabled
    if payload.email_enabled is not None:
        row.email_enabled = payload.email_enabled
    if payload.email_address is not None:
        row.email_address = str(payload.email_address)
    await session.commit()
    await session.refresh(row)
    return SuccessResponse(data=NotificationSettingsOut(
        slack_enabled=row.slack_enabled,
        email_enabled=row.email_enabled,
        email_address=row.email_address,
        providers=list_provider_status(),
    ))
