"""Deep readiness probe tests (§28)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_ready_ok_when_database_healthy(api: AsyncClient) -> None:
    response = await api.get("/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"] == {"database": "ok"}
