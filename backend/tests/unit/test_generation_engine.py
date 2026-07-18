"""Unit tests for the Generation Engine + Mock provider (§21)."""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.ml.generation import GenerationRequest, Message, build_engine
from app.ml.generation.engine import UnknownProviderError


@pytest.mark.asyncio
async def test_mock_engine_generates_deterministic_echo() -> None:
    engine = build_engine(Settings(generation_provider="mock"))
    request = GenerationRequest(messages=[Message(role="user", content="hello")])

    result = await engine.generate(request)

    assert result.provider == "mock"
    assert "hello" in result.text
    assert result.cost_usd == 0.0
    assert result.tokens_in > 0
    assert result.tokens_out > 0


@pytest.mark.asyncio
async def test_mock_engine_returns_structured_when_schema_given() -> None:
    engine = build_engine(Settings(generation_provider="mock"))
    schema = {"type": "object", "properties": {"summary": {"type": "string"}}}
    request = GenerationRequest(
        messages=[Message(role="user", content="summarize")],
        output_schema=schema,
    )

    result = await engine.generate(request)

    assert result.structured is not None
    assert result.structured["schema_keys"] == ["summary"]


def test_unknown_provider_raises() -> None:
    with pytest.raises(UnknownProviderError):
        build_engine(Settings(generation_provider="does-not-exist"))
