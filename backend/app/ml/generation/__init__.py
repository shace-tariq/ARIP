"""Generation Engine (§21): provider-agnostic LLM abstraction.

Public surface:
    * `GenerationEngine`   — the facade services call.
    * `GenerationProvider` — the protocol each vendor adapter implements.
    * data types `Message`, `GenerationRequest`, `GenerationResult`.
    * `build_engine`       — constructs a fresh engine from settings.
    * `get_generation_engine` / `reset_generation_engine` — lazy process-wide
      singleton, mirroring `app.ml.embedder.get_embedder`.
"""

from __future__ import annotations

from app.ml.generation.base import (
    GenerationProvider,
    GenerationRequest,
    GenerationResult,
    Message,
    ProviderCapabilities,
)
from app.ml.generation.engine import GenerationEngine, build_engine

_engine: GenerationEngine | None = None


def get_generation_engine() -> GenerationEngine:
    global _engine
    if _engine is None:
        _engine = build_engine()
    return _engine


def reset_generation_engine() -> None:
    """Clear the cached singleton (used by tests to switch providers)."""
    global _engine
    _engine = None


__all__ = [
    "GenerationEngine",
    "GenerationProvider",
    "GenerationRequest",
    "GenerationResult",
    "Message",
    "ProviderCapabilities",
    "build_engine",
    "get_generation_engine",
    "reset_generation_engine",
]
