"""Mock generation provider (§21).

Deterministic, offline, zero-cost. It never makes a network call, which is
exactly what makes it the default in tests and CI and a stand-in for local
development before real provider keys are configured. Behaviour is stable
for a given input so it can back reproducible prompt/regression evals (§27).
"""

from __future__ import annotations

import json

from app.ml.generation.base import (
    GenerationRequest,
    GenerationResult,
    ProviderCapabilities,
)

_APPROX_CHARS_PER_TOKEN = 4


def _approx_tokens(text: str) -> int:
    return max(1, len(text) // _APPROX_CHARS_PER_TOKEN)


class MockProvider:
    """A GenerationProvider that echoes a deterministic, structured response."""

    name = "mock"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            supports_tools=True,
            supports_json=True,
            max_context_tokens=8192,
            streaming=False,
        )

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        last_user = next(
            (m.content for m in reversed(request.messages) if m.role == "user"),
            "",
        )
        text = f"[mock] received {len(request.messages)} message(s); echo: {last_user}"

        structured: dict[str, object] | None = None
        if request.output_schema is not None:
            # Deterministic placeholder that advertises the requested schema.
            structured = {
                "_mock": True,
                "echo": last_user,
                "schema_keys": sorted((request.output_schema.get("properties") or {}).keys()),
            }
            text = json.dumps(structured)

        tokens_in = sum(_approx_tokens(m.content) for m in request.messages)
        tokens_out = _approx_tokens(text)

        return GenerationResult(
            text=text,
            model="mock-1",
            provider=self.name,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=0.0,
            finish_reason="stop",
            structured=structured,
            provider_meta={"deterministic": True},
        )
