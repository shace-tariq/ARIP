"""Shared API dependencies (§4).

M0 exposes the Generation Engine as an injectable dependency. Auth
(`current_user`) and DB-session dependencies are added in M1/M2 — they are
intentionally absent here per the M0 scope.
"""

from __future__ import annotations

from functools import lru_cache

from app.ml.generation import GenerationEngine, build_engine


@lru_cache
def get_generation_engine() -> GenerationEngine:
    """Provide a process-wide GenerationEngine (built from settings)."""
    return build_engine()
