"""Typed application configuration (§4).

Settings are loaded from environment variables (and an optional local
`.env`) via pydantic-settings. Missing-but-required values fail fast at
import/boot time rather than surfacing as runtime errors deep in a request.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ---- App ----
    app_name: str = "Talent Intelligence Platform"
    environment: str = Field(default="development")
    log_level: str = Field(default="INFO")

    # ---- Infrastructure (defaults target docker-compose service names) ----
    database_url: str = Field(
        default="postgresql+asyncpg://tip:tip_dev_password@localhost:5432/tip"
    )
    redis_url: str = Field(default="redis://localhost:6379/0")

    minio_endpoint: str = Field(default="localhost:9000")
    minio_access_key: str = Field(default="minioadmin")
    minio_secret_key: str = Field(default="minioadmin")
    minio_bucket: str = Field(default="tip-uploads")

    # ---- Generation Engine (§21). M0 implements only "mock". ----
    generation_provider: str = Field(default="mock")

    # ---- API ----
    cors_origins: str = Field(default="http://localhost:3000")

    @property
    def cors_origin_list(self) -> list[str]:
        """CORS origins as a list (env supplies a comma-separated string)."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    """Cached settings accessor — one Settings instance per process."""
    return Settings()
