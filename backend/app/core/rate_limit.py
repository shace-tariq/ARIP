"""Rate limiting (§13).

A single slowapi Limiter keyed by client IP. Storage is configurable:
``memory://`` for single-process/dev/tests, ``redis://…`` in production so
limits are shared across API replicas. Auth endpoints opt in via the
``@limiter.limit`` decorator.
"""

from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import get_settings

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=get_settings().rate_limit_storage_uri,
    default_limits=[],
    headers_enabled=True,
)
