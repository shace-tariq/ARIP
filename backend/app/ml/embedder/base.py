"""Embedder contract (§8).

Kept dependency-free (no sentence-transformers/torch import) so callers can
type against it without pulling in the heavy ML stack.
"""

from __future__ import annotations

import math
from typing import Protocol, runtime_checkable


@runtime_checkable
class Embedder(Protocol):
    model_name: str
    dimension: int

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Cosine similarity between two vectors, in [-1, 1].

    Used for the SQLite test fallback and for any Python-side scoring
    (§11 match scoring, M4). Production similarity search runs natively in
    Postgres via pgvector's `<=>` operator (see ResumeEmbeddingRepository).
    """
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)
