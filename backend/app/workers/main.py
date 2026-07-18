"""arq worker entrypoint (§4).

Run with:  arq app.workers.main.WorkerSettings

M0 exposes a single `health_check` task and startup/shutdown hooks. The
Redis connection is derived from settings so the worker and API share one
broker.
"""

from __future__ import annotations

from typing import Any

from arq.connections import RedisSettings

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger

logger = get_logger(__name__)


async def health_check(ctx: dict[str, Any]) -> str:
    """Trivial task proving the worker can accept and run jobs."""
    logger.info("worker.health_check")
    return "ok"


async def startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    configure_logging(settings.log_level, json_output=settings.is_production)
    logger.info("worker.startup", environment=settings.environment)


async def shutdown(ctx: dict[str, Any]) -> None:
    logger.info("worker.shutdown")


class WorkerSettings:
    """arq configuration object (attributes read by the arq CLI)."""

    functions = [health_check]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
