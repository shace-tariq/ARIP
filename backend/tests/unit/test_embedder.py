"""Unit tests for the embedder abstraction (§8, M3)."""

from __future__ import annotations

import pytest

from app.ml.embedder.base import cosine_similarity
from app.ml.embedder.fake import FakeEmbedder


@pytest.mark.asyncio
async def test_fake_embedder_is_deterministic() -> None:
    embedder = FakeEmbedder(dimension=64)
    a = await embedder.embed(["Python backend engineer"])
    b = await embedder.embed(["Python backend engineer"])
    assert a == b


@pytest.mark.asyncio
async def test_fake_embedder_vectors_are_normalized() -> None:
    embedder = FakeEmbedder(dimension=64)
    [vector] = await embedder.embed(["some resume text with several words"])
    norm = sum(v * v for v in vector) ** 0.5
    assert norm == pytest.approx(1.0, abs=1e-6)


@pytest.mark.asyncio
async def test_fake_embedder_shared_vocabulary_scores_higher() -> None:
    embedder = FakeEmbedder(dimension=256)
    python_job = "python backend engineer aws docker fastapi"
    python_resume = "senior python developer with aws and docker experience"
    chef_resume = "executive pastry chef fine dining menu planning"

    [job_vec] = await embedder.embed([python_job])
    [py_vec] = await embedder.embed([python_resume])
    [chef_vec] = await embedder.embed([chef_resume])

    assert cosine_similarity(job_vec, py_vec) > cosine_similarity(job_vec, chef_vec)


def test_cosine_similarity_identical_vectors() -> None:
    v = [0.6, 0.8]
    assert cosine_similarity(v, v) == pytest.approx(1.0)


def test_cosine_similarity_orthogonal_vectors() -> None:
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)


def test_cosine_similarity_zero_vector_is_safe() -> None:
    assert cosine_similarity([0.0, 0.0], [1.0, 1.0]) == 0.0
