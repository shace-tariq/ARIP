"""Generation Engine (§21): provider-agnostic LLM abstraction.

Public surface:
    * `GenerationEngine`   — the facade services call.
    * `GenerationProvider` — the protocol each vendor adapter implements.
    * data types `Message`, `GenerationRequest`, `GenerationResult`.
    * `build_engine`       — constructs an engine from settings.
"""

from app.ml.generation.base import (
    GenerationProvider,
    GenerationRequest,
    GenerationResult,
    Message,
    ProviderCapabilities,
)
from app.ml.generation.engine import GenerationEngine, build_engine

__all__ = [
    "GenerationEngine",
    "GenerationProvider",
    "GenerationRequest",
    "GenerationResult",
    "Message",
    "ProviderCapabilities",
    "build_engine",
]
