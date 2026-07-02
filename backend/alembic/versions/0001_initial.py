"""Initial schema (all tables + pgvector extension).

Revision ID: 0001_initial
Revises:
Create Date: 2026-02-01

The schema is fully driven by SQLAlchemy models — we use `Base.metadata` so
this migration always stays in sync with the ORM.
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db import models  # noqa: F401 – registers models

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector;")
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
