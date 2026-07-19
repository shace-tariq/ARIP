"""Shared pytest fixtures.

Auth/DB tests run against an in-memory SQLite database (StaticPool so the
single connection — and therefore the schema and data — persists across
sessions). The app's `get_db` dependency and the readiness Redis probe are
overridden so tests are fully hermetic (no Postgres/Redis needed).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  (register models on Base.metadata)
import app.services.job_service as job_service_module
import app.workers.tasks.resume as resume_task
from app.api import health
from app.api.deps import get_db, get_queue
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

# Small skills fixture set for M2+ tests (independent of the migration's
# production seed — tests build schema via create_all, not real migrations).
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


class InlineQueue:
    """Fake job queue: runs `parse_resume` inline instead of via arq/Redis."""

    def __init__(self) -> None:
        self.enqueued: list[tuple[str, tuple[Any, ...]]] = []

    async def enqueue_job(self, function: str, *args: Any, **kwargs: Any) -> None:
        self.enqueued.append((function, args))
        if function == "parse_resume":
            await resume_task.parse_resume({}, *args)


class FakeStorage:
    """In-memory object store standing in for MinIO in tests."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    async def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = data

    async def get_bytes(self, key: str) -> bytes:
        if key not in self.objects:
            raise storage.StorageObjectNotFoundError(key)
        return self.objects[key]


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Sync client for endpoints that need no database (liveness, metrics)."""
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest_asyncio.fixture
async def api(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    """Async client backed by a seeded in-memory DB, Redis probe stubbed ok.

    The job queue and object storage are faked so upload -> parse -> candidate
    runs fully in-process (see `InlineQueue`, `FakeStorage`) without Redis or
    MinIO — the worker task itself executes, giving true pipeline coverage.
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

    # The worker task resolves its own session via get_sessionmaker(); point
    # it at the same in-memory engine used by the API's overridden get_db.
    monkeypatch.setattr(resume_task, "get_sessionmaker", lambda: session_maker)

    fake_storage = FakeStorage()
    monkeypatch.setattr(storage, "put_bytes", fake_storage.put_bytes)
    monkeypatch.setattr(storage, "get_bytes", fake_storage.get_bytes)

    # Deterministic, offline embedder (§8 mirror of the Mock generation
    # provider) — patched at each import site, same pattern as get_sessionmaker.
    fake_embedder = FakeEmbedder(dimension=384)
    monkeypatch.setattr(resume_task, "get_embedder", lambda: fake_embedder)
    monkeypatch.setattr(job_service_module, "get_embedder", lambda: fake_embedder)

    app = create_app()

    async def _override_db() -> AsyncIterator:
        async with session_maker() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db

    queue = InlineQueue()

    async def _override_queue() -> Any:
        return queue

    app.dependency_overrides[get_queue] = _override_queue

    async def _ok() -> str:
        return "ok"

    health.ping_redis = _ok  # type: ignore[assignment]

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        http_client.queue = queue  # type: ignore[attr-defined]  # exposed for test assertions
        yield http_client

    await engine.dispose()
