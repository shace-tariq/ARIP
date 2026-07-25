"""Object storage client (§13) — Supabase Storage.

Uses the official `supabase-py` async client (native asyncio, no thread
offloading needed — unlike the previous MinIO SDK). A lazy module-level
singleton mirrors the pattern used for the DB engine (app.db.session).

Uses the **service role key** (server-side, bypasses RLS) since this is
trusted backend code acting on behalf of authenticated users — never
expose that key to the browser.
"""

from __future__ import annotations

from storage3.exceptions import StorageApiError
from supabase import AsyncClient, acreate_client

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_client: AsyncClient | None = None


async def get_client() -> AsyncClient:
    global _client
    if _client is None:
        settings = get_settings()
        key = settings.supabase_service_role_key or settings.supabase_anon_key
        _client = await acreate_client(settings.supabase_url, key)
    return _client


async def ensure_bucket() -> None:
    """Create the configured bucket if it does not already exist (dev convenience)."""
    settings = get_settings()
    client = await get_client()
    buckets = await client.storage.list_buckets()
    if not any(b.id == settings.supabase_storage_bucket for b in buckets):
        await client.storage.create_bucket(
            settings.supabase_storage_bucket, options={"public": False}
        )


async def put_bytes(key: str, data: bytes, content_type: str) -> None:
    """Upload raw bytes under `key` in the configured bucket."""
    settings = get_settings()
    client = await get_client()
    await client.storage.from_(settings.supabase_storage_bucket).upload(
        key, data, file_options={"content-type": content_type, "upsert": "true"}
    )


async def get_bytes(key: str) -> bytes:
    """Fetch raw bytes stored under `key`. Raises StorageObjectNotFoundError if missing."""
    settings = get_settings()
    client = await get_client()
    try:
        return await client.storage.from_(settings.supabase_storage_bucket).download(key)
    except StorageApiError as exc:
        # Supabase Storage reports the real HTTP status as a string inside
        # the JSON body (`statusCode`), separate from the outer transport
        # status, which is uniformly 400 for storage API errors.
        if exc.code == "not_found" or str(exc.status) == "404":
            raise StorageObjectNotFoundError(key) from exc
        raise


async def delete_object(key: str) -> None:
    """Delete a stored object if it exists."""
    settings = get_settings()
    client = await get_client()
    await client.storage.from_(settings.supabase_storage_bucket).remove([key])


class StorageObjectNotFoundError(Exception):
    def __init__(self, key: str) -> None:
        self.key = key
        super().__init__(f"Object not found in storage: {key}")
