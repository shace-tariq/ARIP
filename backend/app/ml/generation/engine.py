"""Generation Engine facade (§21).

Services call `GenerationEngine.generate(...)`; the engine delegates to the
configured provider and emits a uniform observability log line (token/cost
capture lives here so it is provider-agnostic — §28).

`build_engine` is the single place that maps the `GENERATION_PROVIDER`
setting to a concrete provider — selection is config-driven, so adding a
vendor is a one-line registration that never touches calling code.
"""

from __future__ import annotations

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.ml.generation.base import (
    GenerationProvider,
    GenerationRequest,
    GenerationResult,
)
from app.ml.generation.providers.claude import ClaudeProvider
from app.ml.generation.providers.mock import MockProvider

logger = get_logger(__name__)

# Registry of available providers. OpenAI/Gemini/Ollama are documented in
# the architecture (§21) but not implemented — out of scope for the
# ML-portfolio pivot, which prioritizes one real, working integration.
_PROVIDERS: dict[str, type[GenerationProvider]] = {
    "mock": MockProvider,
    "claude": ClaudeProvider,
}


class UnknownProviderError(ValueError):
    """Raised when GENERATION_PROVIDER names a provider that is not wired."""


class GenerationEngine:
    def __init__(self, provider: GenerationProvider) -> None:
        self._provider = provider

    @property
    def provider_name(self) -> str:
        return self._provider.name

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        result = await self._provider.generate(request)
        logger.info(
            "generation.completed",
            provider=result.provider,
            model=result.model,
            tokens_in=result.tokens_in,
            tokens_out=result.tokens_out,
            cost_usd=result.cost_usd,
            finish_reason=result.finish_reason,
        )
        return result


def build_engine(settings: Settings | None = None) -> GenerationEngine:
    """Construct a GenerationEngine from settings."""
    settings = settings or get_settings()
    key = settings.generation_provider.lower()
    provider_cls = _PROVIDERS.get(key)
    if provider_cls is None:
        raise UnknownProviderError(
            f"GENERATION_PROVIDER='{key}' is not registered. Available: {sorted(_PROVIDERS)}"
        )
    return GenerationEngine(provider_cls())
