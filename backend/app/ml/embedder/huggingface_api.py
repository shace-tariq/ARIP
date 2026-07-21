"""Remote embeddings via the Hugging Face Inference API (§8).

Exists specifically so the deployed Vercel function never has to import
torch/sentence-transformers at all — the model runs on Hugging Face's
hosted infrastructure instead of inside the serverless function. Uses the
same model (`all-MiniLM-L6-v2`, 384-dim by default) as the local
`SentenceTransformerEmbedder`, so it is a drop-in replacement: no
dimension change, no new migration, no change to any caller. Selected via
`EMBEDDING_PROVIDER=huggingface_api`.

`httpx` is a core runtime dependency (not a torch-sized one) specifically
so this provider can exist without pulling in any ML framework.
"""

from __future__ import annotations

from typing import Any, cast

import httpx

from app.core.config import get_settings

_TIMEOUT_SECONDS = 30.0


def _to_repo_id(model_name: str) -> str:
    """`SentenceTransformer("all-MiniLM-L6-v2")` resolves short names to the
    `sentence-transformers/` org automatically; the raw Inference API needs
    the full repo id, so mirror that resolution here for names that already
    don't contain a namespace."""
    return model_name if "/" in model_name else f"sentence-transformers/{model_name}"


def _mean_pool(token_vectors: list[list[float]]) -> list[float]:
    return [sum(dim) / len(dim) for dim in zip(*token_vectors, strict=True)]


def _as_sentence_vectors(payload: Any) -> list[list[float]]:
    """Normalize the Inference API's feature-extraction response.

    For sentence-transformers models the API usually returns pre-pooled
    sentence vectors (`list[list[float]]`); some backends instead return
    token-level embeddings (`list[list[list[float]]]`), which are mean-
    pooled here down to one vector per input to match every other
    Embedder's `list[list[float]]` contract.
    """
    if isinstance(payload, list) and payload and payload[0] and isinstance(payload[0][0], list):
        return [_mean_pool(token_vectors) for token_vectors in payload]
    return cast(list[list[float]], payload)


class HuggingFaceAPIEmbedder:
    def __init__(self, model_name: str, api_key: str, api_base: str) -> None:
        self.model_name = model_name
        self.dimension = get_settings().embedding_dimension
        self._api_key = api_key
        self._url = f"{api_base.rstrip('/')}/{_to_repo_id(model_name)}"

    async def embed(self, texts: list[str]) -> list[list[float]]:
        async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
            response = await client.post(
                self._url,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"inputs": texts, "options": {"wait_for_model": True}},
            )
            response.raise_for_status()
            return _as_sentence_vectors(response.json())
