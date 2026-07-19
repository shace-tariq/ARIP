"""Embedder (§8): text -> vector, with a lazy process-wide singleton.

`EMBEDDING_PROVIDER` selects the implementation: "sentence-transformers"
(default, real model) or "fake" (deterministic, offline — used by tests via
dependency override, mirroring the Generation Engine's Mock provider).

There is no Model Registry table (§22) in this milestone — the pivot to an
ML-portfolio focus prioritizes the embedding/search/matching pipeline over
registry infrastructure. Each embedding row instead carries `model_version`
directly (still versioned, still §7-compliant, just without the extra CRUD
layer). Swapping models means bumping `EMBEDDING_MODEL`/`EMBEDDING_DIMENSION`
and writing a fresh migration — the "never mix vector spaces" rule still
holds, enforced by convention rather than a registry table.
"""

from __future__ import annotations

from app.core.config import get_settings
from app.ml.embedder.base import Embedder, cosine_similarity
from app.ml.embedder.fake import FakeEmbedder
from app.ml.embedder.sentence_transformer import SentenceTransformerEmbedder

_embedder: Embedder | None = None


def get_embedder() -> Embedder:
    global _embedder
    if _embedder is None:
        settings = get_settings()
        if settings.embedding_provider == "fake":
            _embedder = FakeEmbedder(dimension=settings.embedding_dimension)
        else:
            _embedder = SentenceTransformerEmbedder(model_name=settings.embedding_model)
    return _embedder


def reset_embedder() -> None:
    """Clear the cached singleton (used by tests to switch providers)."""
    global _embedder
    _embedder = None


__all__ = [
    "Embedder",
    "FakeEmbedder",
    "SentenceTransformerEmbedder",
    "cosine_similarity",
    "get_embedder",
    "reset_embedder",
]
