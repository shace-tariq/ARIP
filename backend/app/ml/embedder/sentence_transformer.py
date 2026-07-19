"""Sentence-Transformers embedder (§8).

`sentence-transformers` is synchronous; encoding is offloaded to a thread
via `asyncio.to_thread` so it never blocks the worker/API event loop. The
model itself is loaded lazily and cached per process (loading is the
expensive part — encoding reuses the loaded model). The import itself is
also deferred into the loader function so that importing this module (and
therefore `app.ml.embedder`) never forces the torch/sentence-transformers
dependency onto a process that only uses the Fake embedder (tests, CI).

Default model is `all-MiniLM-L6-v2` (384-dim, fast, no query/passage prompt
prefix) — per docs/ARCHITECTURE.md §8, `bge-base-en-v1.5` is the recommended
upgrade path for retrieval quality; MiniLM is deliberately used "for local
tests" and fast default runs. Swap via the `EMBEDDING_MODEL` setting.
"""

from __future__ import annotations

import asyncio
from typing import Any

from app.core.config import get_settings

_model_cache: dict[str, Any] = {}


def _load_model(model_name: str) -> Any:
    if model_name not in _model_cache:
        from sentence_transformers import SentenceTransformer

        _model_cache[model_name] = SentenceTransformer(model_name)
    return _model_cache[model_name]


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self.model_name = model_name
        # A plain attribute (not a property computed from the loaded model)
        # so the class structurally satisfies the Embedder protocol without
        # forcing the model to load just to read `.dimension`; the
        # configured value must match the model's real output dim (§7).
        self.dimension = get_settings().embedding_dimension
        self._model: Any = None

    def _get_model(self) -> Any:
        if self._model is None:
            self._model = _load_model(self.model_name)
        return self._model

    async def embed(self, texts: list[str]) -> list[list[float]]:
        def _encode() -> list[list[float]]:
            vectors = self._get_model().encode(texts, normalize_embeddings=True)
            return [v.tolist() for v in vectors]

        return await asyncio.to_thread(_encode)
