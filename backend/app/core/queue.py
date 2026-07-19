"""arq job queue accessor (§4).

Lazy async singleton, mirroring the DB engine pattern in app.db.session — no
Redis connection is opened until the first job is enqueued. Kept behind a
thin `JobQueue` protocol so API tests can substitute a fake queue via
FastAPI dependency overrides without needing a real Redis instance.
"""

from __future__ import annotations

import asyncio
from typing import Any, Protocol

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from app.core.config import get_settings

_pool: ArqRedis | None = None
_lock = asyncio.Lock()


class JobQueue(Protocol):
    async def enqueue_job(self, function: str, *args: Any, **kwargs: Any) -> Any: ...


async def get_arq_pool() -> ArqRedis:
    global _pool
    if _pool is None:
        async with _lock:
            if _pool is None:
                _pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
    return _pool
