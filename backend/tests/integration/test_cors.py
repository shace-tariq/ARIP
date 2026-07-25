"""CORS regression tests.

Vercel gives every preview/branch deployment its own unique URL
(https://<project>-<hash>-<team>.vercel.app) that changes on every push —
`allow_origin_regex` (app.core.config.cors_origin_regex) is what lets those
preview deployments call the API, since a static allow_origins list can
never enumerate every future hash. These tests pin that behavior down so a
future change to the regex/CORS wiring can't silently regress it.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_allows_vercel_preview_deployment_origin(api: AsyncClient) -> None:
    origin = "https://arip-f227-1xzkd1mvu-shaces-projects.vercel.app"
    response = await api.get("/health", headers={"Origin": origin})

    assert response.headers.get("access-control-allow-origin") == origin


@pytest.mark.asyncio
async def test_allows_configured_production_origin(api: AsyncClient) -> None:
    origin = "https://arip-f227.vercel.app"
    response = await api.get("/health", headers={"Origin": origin})

    assert response.headers.get("access-control-allow-origin") == origin


@pytest.mark.asyncio
async def test_rejects_unrelated_origin(api: AsyncClient) -> None:
    response = await api.get("/health", headers={"Origin": "https://evil.example.com"})

    assert "access-control-allow-origin" not in response.headers
