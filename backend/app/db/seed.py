"""Idempotent admin seeding for local development only.

Production never seeds users — registration happens via the public
`POST /api/v1/auth/register` endpoint.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config.logging import get_logger
from ..config.settings import settings
from ..utils.security import hash_password
from .models import User

logger = get_logger(__name__)


async def seed_admin(session: AsyncSession) -> None:
    """Create the dev admin only if ENVIRONMENT=development and not already present."""
    if not settings.is_development:
        logger.info("admin_seed_skipped", reason="non_dev_environment", env=settings.ENVIRONMENT)
        return

    email = settings.ADMIN_EMAIL.strip().lower()
    if not email or not settings.ADMIN_PASSWORD:
        logger.warning("admin_seed_skipped", reason="missing_admin_env_vars")
        return

    existing = await session.execute(select(User).where(User.email == email))
    if existing.scalar_one_or_none() is not None:
        logger.info("admin_seed_skipped", reason="already_exists", email=email)
        return

    user = User(
        email=email,
        hashed_password=hash_password(settings.ADMIN_PASSWORD),
        full_name="Default Admin",
        is_active=True,
        is_admin=True,
    )
    session.add(user)
    await session.commit()
    logger.info("admin_seed_created", email=email)
