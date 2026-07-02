"""Add notification_settings table.

Revision ID: 0002_notification_settings
Revises: 0001_initial
"""
from __future__ import annotations

from alembic import op

from app.db.base import Base
from app.api.v1.settings import NotificationSettings  # noqa: F401 – registers model

revision = "0002_notification_settings"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    NotificationSettings.__table__.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    NotificationSettings.__table__.drop(bind=bind, checkfirst=True)
