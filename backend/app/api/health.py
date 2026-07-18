"""Health & readiness endpoints (§16).

Mounted at the app root (unversioned) so container orchestration and load
balancers have stable probe URLs independent of API versioning.

M0 semantics:
    * /health — liveness: the process is up. No external checks.
    * /ready  — readiness: reports which dependencies would be checked.
                Deep dependency checks (DB/Redis pings) land in M1.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app import __version__
from app.core.config import get_settings
from app.observability.trace import get_trace_id

router = APIRouter(tags=["health"])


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


@router.get("/ready", response_model=ReadyResponse, summary="Readiness probe")
async def ready() -> ReadyResponse:
    # M0: dependencies are declared but not actively probed yet.
    checks = {"database": "not_checked", "redis": "not_checked"}
    return ReadyResponse(status="ok", checks=checks)
