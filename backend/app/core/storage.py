"""Object storage client (§13) — MinIO / S3-compatible.

The `minio` SDK is synchronous; calls are offloaded to a thread via
`asyncio.to_thread` so the API/worker event loop is never blocked. A lazy
module-level singleton mirrors the pattern used for the DB engine
(app.db.session) — no client is constructed until first use.
"""

from __future__ import annotations

import asyncio
import io

from minio import Minio
from minio.error import S3Error

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_client: Minio | None = None


def get_client() -> Minio:
    global _client
    if _client is None:
        settings = get_settings()
        _client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
    return _client


async def ensure_bucket() -> None:
    """Create the configured bucket if it does not already exist."""
    settings = get_settings()
    client = get_client()

    def _ensure() -> None:
        if not client.bucket_exists(settings.minio_bucket):
            client.make_bucket(settings.minio_bucket)

    await asyncio.to_thread(_ensure)


async def put_bytes(key: str, data: bytes, content_type: str) -> None:
    """Upload raw bytes under `key` in the configured bucket."""
    settings = get_settings()
    client = get_client()

    def _put() -> None:
        client.put_object(
            settings.minio_bucket,
            key,
            io.BytesIO(data),
            length=len(data),
            content_type=content_type,
        )

    await asyncio.to_thread(_put)


async def get_bytes(key: str) -> bytes:
    """Fetch raw bytes stored under `key`. Raises StorageObjectNotFoundError if missing."""
    settings = get_settings()
    client = get_client()

    def _get() -> bytes:
        response = client.get_object(settings.minio_bucket, key)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    try:
        return await asyncio.to_thread(_get)
    except S3Error as exc:
        if exc.code == "NoSuchKey":
            raise StorageObjectNotFoundError(key) from exc
        raise


class StorageObjectNotFoundError(Exception):
    def __init__(self, key: str) -> None:
        self.key = key
        super().__init__(f"Object not found in storage: {key}")
