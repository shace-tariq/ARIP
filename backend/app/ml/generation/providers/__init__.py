"""Generation providers (§21): Mock (default, offline) and Claude (real LLM)."""

from app.ml.generation.providers.claude import ClaudeProvider
from app.ml.generation.providers.mock import MockProvider

__all__ = ["ClaudeProvider", "MockProvider"]
