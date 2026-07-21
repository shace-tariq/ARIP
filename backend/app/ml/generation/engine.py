"""Generation Engine facade."""

from __future__ import annotations

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.ml.generation.base import (
    GenerationProvider,
    GenerationRequest,
    GenerationResult,
)

logger = get_logger(__name__)
_PROVIDERS = {"mock", "claude"}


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
    if key == "mock":
        from app.ml.generation.providers.mock import MockProvider

        provider: GenerationProvider = MockProvider()
    elif key == "claude":
        from app.ml.generation.providers.claude import ClaudeProvider

        provider = ClaudeProvider()
    else:
        raise UnknownProviderError(
            f"GENERATION_PROVIDER='{key}' is not registered. Available: {sorted(_PROVIDERS)}"
        )
    return GenerationEngine(provider)
