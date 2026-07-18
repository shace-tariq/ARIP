"""Generation providers (§21).

M0 ships only the deterministic Mock provider. Real vendor adapters
(Claude, OpenAI, Gemini, Ollama) are added in M5 behind the same
`GenerationProvider` protocol.
"""

from app.ml.generation.providers.mock import MockProvider

__all__ = ["MockProvider"]
