"""Pytest fixtures: isolated async DB session + FastAPI test client.

We override the app's async engine with a NullPool version so that each test
gets a fresh connection — this avoids asyncpg protocol state errors that
occur when connections created in one event loop are reused in another.
"""
from __future__ import annotations

import os
import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

# Ensure settings load before importing app.
os.environ.setdefault("ENVIRONMENT", "test")

from app.config.settings import settings  # noqa: E402
from app.db import session as db_session_module  # noqa: E402
from app.db.base import Base  # noqa: E402

# Replace the shared engine with a NullPool one to isolate each test run.
_test_engine = create_async_engine(
    settings.DATABASE_URL, poolclass=NullPool, echo=False
)
_test_sessionmaker = async_sessionmaker(
    bind=_test_engine, expire_on_commit=False, autoflush=False
)
db_session_module.async_engine = _test_engine
db_session_module.AsyncSessionLocal = _test_sessionmaker

from app.main import app  # noqa: E402


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _prepare_db():
    async with _test_engine.begin() as conn:
        await conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector;")
        await conn.run_sync(Base.metadata.create_all)
    yield
    await _test_engine.dispose()


@pytest_asyncio.fixture
async def client() -> AsyncClient:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
async def registered_user(client: AsyncClient) -> dict:
    email = f"user_{uuid.uuid4().hex[:8]}@example.com"
    password = "TestPassword123!"
    r = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Test"},
    )
    assert r.status_code == 201, r.text
    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert login.status_code == 200, login.text
    token = login.json()["data"]["access_token"]
    return {"email": email, "password": password, "token": token}
