"""Shared pytest fixtures.

Auth/DB tests run against an in-memory SQLite database (StaticPool so the
single connection — and therefore the schema and data — persists across
sessions). The app's `get_db` dependency is overridden so tests are fully
hermetic (no Supabase/Postgres needed).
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
import app.services.job_service as job_service_module
import app.services.resume_service as resume_service_module
from app.api.deps import get_db
from app.core import storage
from app.core.rate_limit import limiter
from app.db.base import Base
from app.main import create_app
from app.ml.embedder.fake import FakeEmbedder
from app.models.rbac import Permission, Role
from app.models.skill import Skill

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

# Small skills fixture set (independent of the migration's production seed —
# tests build schema via create_all, not real migrations).
_TEST_SKILLS: list[tuple[str, list[str], str]] = [
    ("Python", ["py"], "language"),
    ("SQL", [], "language"),
    ("AWS", ["amazon web services"], "devops"),
    ("Docker", [], "devops"),
    ("React", ["react.js"], "framework"),
    ("Kubernetes", ["k8s"], "devops"),
    ("FastAPI", [], "framework"),
]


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


async def _seed_skills(session_maker: async_sessionmaker) -> None:
    async with session_maker() as session:
        session.add_all(
            Skill(canonical_name=name, aliases=aliases, category=category)
            for name, aliases, category in _TEST_SKILLS
        )
        await session.commit()


class FakeStorage:
    """In-memory object store standing in for Supabase Storage in tests."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    async def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = data

    async def get_bytes(self, key: str) -> bytes:
        if key not in self.objects:
            raise storage.StorageObjectNotFoundError(key)
        return self.objects[key]

    async def delete_object(self, key: str) -> None:
        self.objects.pop(key, None)


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Sync client for endpoints that need no database (liveness, metrics)."""
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest_asyncio.fixture
async def api(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    """Async client backed by a seeded in-memory DB.

    Object storage and the embedder are faked (see `FakeStorage`,
    `FakeEmbedder`) so upload -> parse -> embed -> candidate runs fully
    in-process, synchronously, exactly as it does in production — no
    Supabase or real model download required.
    """
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    await _seed_rbac(session_maker)
    await _seed_skills(session_maker)

    fake_storage = FakeStorage()
    monkeypatch.setattr(storage, "put_bytes", fake_storage.put_bytes)
    monkeypatch.setattr(storage, "get_bytes", fake_storage.get_bytes)
    monkeypatch.setattr(storage, "delete_object", fake_storage.delete_object)

    # Deterministic, offline embedder (§8 mirror of the Mock generation
    # provider) — patched at each import site that resolved it directly.
    fake_embedder = FakeEmbedder(dimension=384)
    monkeypatch.setattr(resume_service_module, "get_embedder", lambda: fake_embedder)
    monkeypatch.setattr(job_service_module, "get_embedder", lambda: fake_embedder)

    app = create_app()

    async def _override_db() -> AsyncIterator:
        async with session_maker() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client

    await engine.dispose()
