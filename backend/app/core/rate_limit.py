"""Rate limiting (§13).

A single slowapi Limiter keyed by client IP, backed by in-process memory
storage — sufficient for a single-instance/serverless-function deployment
(Vercel). Auth endpoints opt in via the ``@limiter.limit`` decorator.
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
