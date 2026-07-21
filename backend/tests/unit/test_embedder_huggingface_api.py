"""Unit tests for the Hugging Face Inference API embedder (§8).

No real network calls — `httpx.AsyncClient.post` is monkeypatched with a
canned response, mirroring how FakeEmbedder keeps the other embedder tests
fully offline/deterministic.
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from app.ml.embedder.huggingface_api import HuggingFaceAPIEmbedder


def _canned_response(payload: object) -> httpx.Response:
    return httpx.Response(
        200, json=payload, request=httpx.Request("POST", "https://example.test")
    )


@pytest.mark.asyncio
async def test_short_model_name_is_prefixed_with_sentence_transformers_org(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen_urls: list[str] = []

    async def fake_post(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        seen_urls.append(url)
        return _canned_response([[0.1, 0.2, 0.3]])

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    embedder = HuggingFaceAPIEmbedder(
        model_name="all-MiniLM-L6-v2",
        api_key="test-key",
        api_base="https://api.example.test/pipe",
    )
    vectors = await embedder.embed(["hello world"])

    assert vectors == [[0.1, 0.2, 0.3]]
    assert seen_urls == ["https://api.example.test/pipe/sentence-transformers/all-MiniLM-L6-v2"]


@pytest.mark.asyncio
async def test_already_namespaced_model_name_is_untouched(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen_urls: list[str] = []

    async def fake_post(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        seen_urls.append(url)
        return _canned_response([[0.0]])

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    embedder = HuggingFaceAPIEmbedder(
        model_name="some-org/some-model",
        api_key="test-key",
        api_base="https://api.example.test/pipe",
    )
    await embedder.embed(["hello"])

    assert seen_urls == ["https://api.example.test/pipe/some-org/some-model"]


@pytest.mark.asyncio
async def test_pre_pooled_sentence_vectors_pass_through_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_post(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        return _canned_response([[0.1, 0.2], [0.3, 0.4]])

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    embedder = HuggingFaceAPIEmbedder(
        model_name="all-MiniLM-L6-v2", api_key="test-key", api_base="https://api.example.test"
    )
    vectors = await embedder.embed(["a", "b"])

    assert vectors == [[0.1, 0.2], [0.3, 0.4]]


@pytest.mark.asyncio
async def test_token_level_output_is_mean_pooled(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_post(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        # Token-level output: one input, 2 tokens x 2 dims.
        return _canned_response([[[1.0, 2.0], [3.0, 4.0]]])

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    embedder = HuggingFaceAPIEmbedder(
        model_name="all-MiniLM-L6-v2", api_key="test-key", api_base="https://api.example.test"
    )
    vectors = await embedder.embed(["hello"])

    assert vectors == [[2.0, 3.0]]  # mean of [1, 3] and [2, 4] per dimension


@pytest.mark.asyncio
async def test_sends_bearer_auth_header_and_inputs_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    async def fake_post(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        captured.update(kwargs)
        return _canned_response([[0.0]])

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    embedder = HuggingFaceAPIEmbedder(
        model_name="all-MiniLM-L6-v2",
        api_key="secret-token",
        api_base="https://api.example.test",
    )
    await embedder.embed(["a", "b"])

    assert captured["headers"]["Authorization"] == "Bearer secret-token"
    assert captured["json"]["inputs"] == ["a", "b"]
    assert captured["json"]["options"] == {"wait_for_model": True}


@pytest.mark.asyncio
async def test_raises_on_http_error_status(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_post(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        return httpx.Response(
            503, json={"error": "loading"}, request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    embedder = HuggingFaceAPIEmbedder(
        model_name="all-MiniLM-L6-v2", api_key="test-key", api_base="https://api.example.test"
    )
    with pytest.raises(httpx.HTTPStatusError):
        await embedder.embed(["hello"])
