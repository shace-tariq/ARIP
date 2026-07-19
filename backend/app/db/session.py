"""Async SQLAlchemy engine and session factory (§4).

The engine is created lazily on first use, so importing this module (and the
app) never opens a connection or eagerly imports the DB driver. This keeps
startup resilient and lets tests swap in a different engine without the
production driver being present (tests override the `get_db` dependency
directly and never call `get_engine()` — this module is asyncpg/Postgres-only).

On Vercel's Python runtime, point `DATABASE_URL` at Supabase's **Transaction
pooler** connection string (port 6543, pgbouncer) rather than the direct
Postgres port (5432) — each function invocation may be a fresh process, and
the pooler avoids exhausting Postgres's connection limit under serverless
concurrency.

The pooler runs pgbouncer in transaction mode, which does not support
asyncpg's client-side prepared-statement cache (a statement prepared on one
pooled connection may be replayed against a different backend connection,
raising `DuplicatePreparedStatementError`/"prepared statement does not
exist"). `statement_cache_size=0` disables that cache. `NullPool` is used
for the same reason `statement_cache_size=0` is: on serverless, an idle
pooled connection can outlive its backend connection under pgbouncer's
management, so pooling is left to pgbouncer itself rather than doubled up
in SQLAlchemy.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        _engine = create_async_engine(
            get_settings().database_url,
            poolclass=NullPool,
            connect_args={"statement_cache_size": 0},
            future=True,
        )
    return _engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    global _sessionmaker
    if _sessionmaker is None:
        _sessionmaker = async_sessionmaker(
            bind=get_engine(), expire_on_commit=False, autoflush=False
        )
    return _sessionmaker


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a request-scoped async session."""
    async with get_sessionmaker()() as session:
        yield session
