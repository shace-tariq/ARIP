"""Deep readiness probe tests (§28)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.api import health


@pytest.mark.asyncio
async def test_ready_ok_when_dependencies_healthy(api: AsyncClient) -> None:
    response = await api.get("/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"] == {"database": "ok", "redis": "ok"}


@pytest.mark.asyncio
async def test_ready_degraded_when_redis_down(api: AsyncClient) -> None:
    async def _fail() -> str:
        return "error"

    health.ping_redis = _fail  # type: ignore[assignment]

    response = await api.get("/ready")

    assert response.status_code == 503
    assert response.json()["checks"]["redis"] == "error"
