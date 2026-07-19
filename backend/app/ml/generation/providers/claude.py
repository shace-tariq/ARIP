"""Claude generation provider (§21) — real LLM integration.

Requires `ANTHROPIC_API_KEY`. Selected via `GENERATION_PROVIDER=claude`;
the Mock provider remains the zero-config default so the app runs without
any API key. System messages are extracted into Anthropic's top-level
`system` parameter (its Messages API keeps them out of the `messages` list).
"""

from __future__ import annotations

from typing import Any

from anthropic import AsyncAnthropic

from app.core.config import get_settings
from app.ml.generation.base import (
    GenerationRequest,
    GenerationResult,
    ProviderCapabilities,
)

# Rough $/1M-token pricing for cost observability (§28); best-effort only,
# not billing-grade. Unknown models fall back to $0 rather than guessing.
_PRICING_PER_MILLION_TOKENS: dict[str, tuple[float, float]] = {
    "claude-sonnet-4-5": (3.0, 15.0),
    "claude-opus-4-5": (15.0, 75.0),
    "claude-haiku-4-5": (0.8, 4.0),
}


def _estimate_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    for prefix, (in_rate, out_rate) in _PRICING_PER_MILLION_TOKENS.items():
        if model.startswith(prefix):
            return (tokens_in * in_rate + tokens_out * out_rate) / 1_000_000
    return 0.0


class ClaudeProvider:
    name = "claude"

    def __init__(self) -> None:
        settings = get_settings()
        self._model = settings.anthropic_model
        self._client = AsyncAnthropic(api_key=settings.anthropic_api_key)

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            supports_tools=True,
            supports_json=False,
            max_context_tokens=200_000,
            streaming=False,
        )

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        system_parts = [m.content for m in request.messages if m.role == "system"]
        turns = [
            {"role": m.role, "content": m.content} for m in request.messages if m.role != "system"
        ]

        # Anthropic's `system` param rejects an explicit None — omit it
        # entirely when there is no system message, rather than passing null.
        kwargs: dict[str, Any] = {}
        if system_parts:
            kwargs["system"] = "\n\n".join(system_parts)

        response = await self._client.messages.create(
            model=self._model,
            messages=turns,  # type: ignore[arg-type]
            max_tokens=request.max_tokens,
            temperature=request.temperature,
            **kwargs,
        )

        text = "".join(block.text for block in response.content if block.type == "text")
        tokens_in = response.usage.input_tokens
        tokens_out = response.usage.output_tokens

        return GenerationResult(
            text=text,
            model=self._model,
            provider=self.name,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=_estimate_cost(self._model, tokens_in, tokens_out),
            finish_reason=response.stop_reason or "stop",
            provider_meta={"response_id": response.id},
        )
