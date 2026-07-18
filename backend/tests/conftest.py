"""Shared pytest fixtures.

Auth/DB tests run against an in-memory SQLite database (StaticPool so the
single connection — and therefore the schema and data — persists across
sessions). The app's `get_db` dependency and the readiness Redis probe are
overridden so tests are fully hermetic (no Postgres/Redis needed).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  (register models on Base.metadata)
from app.api import health
from app.api.deps import get_db
from app.core.rate_limit import limiter
from app.db.base import Base
from app.main import create_app
from app.models.rbac import Permission, Role

# Disable rate limiting during tests (deterministic, no 429 flakes).
limiter.enabled = False

_PERMISSION_CODES = [
    "candidates:read",
    "candidates:write",
    "jobs:read",
    "jobs:write",
    "reports:read",
    "reports:generate",
    "search:execute",
    "users:read",
    "users:manage",
    "org:manage",
]
_RECRUITER_CODES = _PERMISSION_CODES[:-2]  # everything except users:manage / org:manage


async def _seed_rbac(session_maker: async_sessionmaker) -> None:
    async with session_maker() as session:
        perms = {code: Permission(code=code, description=code) for code in _PERMISSION_CODES}
        session.add_all(list(perms.values()))
        session.add(Role(name="admin", is_system=True, permissions=list(perms.values())))
        session.add(
            Role(
                name="recruiter",
                is_system=True,
                permissions=[perms[c] for c in _RECRUITER_CODES],
            )
        )
        await session.commit()


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Sync client for endpoints that need no database (liveness, metrics)."""
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest_asyncio.fixture
async def api() -> AsyncIterator[AsyncClient]:
    """Async client backed by a seeded in-memory DB, Redis probe stubbed ok."""
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    await _seed_rbac(session_maker)

    app = create_app()

    async def _override_db() -> AsyncIterator:
        async with session_maker() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db

    async def _ok() -> str:
        return "ok"

    health.ping_redis = _ok  # type: ignore[assignment]

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client

    await engine.dispose()
