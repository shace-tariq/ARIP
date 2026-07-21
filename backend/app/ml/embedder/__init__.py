"""Embedder provider selection.

The public package avoids importing concrete providers at module import time,
so FastAPI startup never imports optional local ML packages. Provider modules
are loaded only when EMBEDDING_PROVIDER is resolved by get_embedder().
"""

from __future__ import annotations

from app.core.config import get_settings
from app.ml.embedder.base import Embedder, cosine_similarity

_embedder: Embedder | None = None


class UnknownEmbeddingProviderError(ValueError):
    """Raised when EMBEDDING_PROVIDER names a provider that is not wired."""


def get_embedder() -> Embedder:
    global _embedder
    if _embedder is None:
        settings = get_settings()
        provider = settings.embedding_provider.lower()
        if provider == "fake":
            from app.ml.embedder.fake import FakeEmbedder

            _embedder = FakeEmbedder(dimension=settings.embedding_dimension)
        elif provider == "huggingface_api":
            from app.ml.embedder.huggingface_api import HuggingFaceAPIEmbedder

            _embedder = HuggingFaceAPIEmbedder(
                model_name=settings.embedding_model,
                api_key=settings.huggingface_api_key,
                api_base=settings.embedding_api_url,
            )
        elif provider == "sentence-transformers":
            from app.ml.embedder.sentence_transformer import SentenceTransformerEmbedder

            _embedder = SentenceTransformerEmbedder(model_name=settings.embedding_model)
        else:
            raise UnknownEmbeddingProviderError(
                "EMBEDDING_PROVIDER must be one of: fake, huggingface_api, sentence-transformers."
            )
    return _embedder


def reset_embedder() -> None:
    """Clear the cached singleton (used by tests to switch providers)."""
    global _embedder
    _embedder = None


__all__ = [
    "Embedder",
    "UnknownEmbeddingProviderError",
    "cosine_similarity",
    "get_embedder",
    "reset_embedder",
]
