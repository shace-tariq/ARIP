"""Generation Engine contract (§21).

These types define the provider-agnostic interface. Vendor adapters
(Claude, OpenAI, Gemini, Ollama) and the Mock provider all conform to
`GenerationProvider`, and all return the same normalized `GenerationResult`
so token/cost accounting (§28) is uniform regardless of vendor.

No vendor SDK is imported here — this module is pure contract.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, runtime_checkable

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True)
class Message:
    """A single chat message."""

    role: Role
    content: str


@dataclass(frozen=True)
class ProviderCapabilities:
    """What a provider can do — the engine negotiates against this (§21)."""

    supports_tools: bool = False
    supports_json: bool = False
    max_context_tokens: int = 8192
    streaming: bool = False


@dataclass(frozen=True)
class GenerationRequest:
    """A provider-agnostic generation request."""

    messages: list[Message]
    # Optional JSON schema for structured output (tool-use / JSON mode).
    output_schema: dict[str, Any] | None = None
    temperature: float = 0.2
    max_tokens: int = 1024
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class GenerationResult:
    """Normalized result returned by every provider."""

    text: str
    model: str
    provider: str
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    finish_reason: str = "stop"
    structured: dict[str, Any] | None = None
    provider_meta: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class GenerationProvider(Protocol):
    """Interface every generation backend implements."""

    name: str

    @property
    def capabilities(self) -> ProviderCapabilities: ...

    async def generate(self, request: GenerationRequest) -> GenerationResult: ...
