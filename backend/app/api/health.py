"""Health & readiness endpoints (§16, §28).

Mounted at the app root (unversioned) so orchestration/load balancers have
stable probe URLs independent of API versioning.

    * /health — liveness: the process is up. No external checks.
    * /ready  — readiness: actively probes the database and Redis; returns
                503 if any dependency is unavailable so traffic is not routed
                to an instance that cannot serve requests.
"""

from __future__ import annotations

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app import __version__
from app.api.deps import get_db
from app.core.config import get_settings
from app.core.logging import get_logger
from app.observability.trace import get_trace_id

router = APIRouter(tags=["health"])
logger = get_logger(__name__)


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    environment: str
    trace_id: str


class ReadyResponse(BaseModel):
    status: str
    checks: dict[str, str]


@router.get("/health", response_model=HealthResponse, summary="Liveness probe")
async def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=__version__,
        environment=settings.environment,
        trace_id=get_trace_id(),
    )


async def check_database(session: AsyncSession) -> str:
    try:
        await session.execute(text("SELECT 1"))
        return "ok"
    except Exception as exc:  # noqa: BLE001 - readiness must not raise
        logger.warning("readiness.database_error", error=str(exc))
        return "error"


async def ping_redis() -> str:
    client = aioredis.from_url(get_settings().redis_url)  # type: ignore[no-untyped-call]
    try:
        await client.ping()
        return "ok"
    except Exception as exc:  # noqa: BLE001 - readiness must not raise
        logger.warning("readiness.redis_error", error=str(exc))
        return "error"
    finally:
        await client.aclose()


@router.get("/ready", response_model=ReadyResponse, summary="Readiness probe")
async def ready(
    response: Response,
    session: AsyncSession = Depends(get_db),
) -> ReadyResponse:
    checks = {
        "database": await check_database(session),
        "redis": await ping_redis(),
    }
    healthy = all(v == "ok" for v in checks.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadyResponse(status="ok" if healthy else "degraded", checks=checks)
