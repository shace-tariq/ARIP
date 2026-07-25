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

    # ---- Database (Supabase Postgres + pgvector) ----
    database_url: str = Field(
        default="postgresql+asyncpg://tip:tip_dev_password@localhost:5432/tip"
    )

    # ---- Supabase (storage + Postgres project) ----
    supabase_url: str = Field(default="")
    supabase_anon_key: str = Field(default="")
    # Server-side storage operations use the service role key (bypasses
    # RLS) — this is trusted backend code, never exposed to the browser.
    supabase_service_role_key: str = Field(default="")
    supabase_storage_bucket: str = Field(default="resumes")

    # ---- Resume ingestion (§9, M2) ----
    # NOTE: Vercel's serverless functions hard-cap the request body at 4.5MB
    # regardless of this setting — requests larger than that are rejected by
    # Vercel's platform before reaching this app at all (a generic platform
    # error, not our own 413 JSON response). On Vercel, set this to 4 (MB)
    # so the app's own validation is the one that fires, with a clean error.
    max_upload_size_mb: int = Field(default=10)
    ocr_min_chars_per_page: int = Field(default=20)  # below this, trigger OCR fallback
    # Providers: local (stdlib+pypdf, optional local OCR when `documents` extra
    # is installed) or remote_http (dedicated parser/OCR worker).
    document_parser_provider: str = Field(default="local")
    document_parser_url: str = Field(default="")
    document_parser_api_key: str = Field(default="")

    # ---- Generation Engine (§21). Providers: mock (default), claude. ----
    generation_provider: str = Field(default="mock")
    anthropic_api_key: str = Field(default="")
    anthropic_model: str = Field(default="claude-sonnet-4-5")

    # ---- Embedder (§8, M3). Providers: sentence-transformers (default, local
    # model — requires the `dev` extra, not installed on Vercel), fake
    # (tests), huggingface_api (remote HTTP call, no torch — used on Vercel
    # so the deployed function never bundles torch/sentence-transformers). ----
    embedding_provider: str = Field(default="sentence-transformers")
    embedding_model: str = Field(default="all-MiniLM-L6-v2")
    embedding_dimension: int = Field(default=384)  # must match embedding_model's output dim
    search_default_limit: int = Field(default=10)
    # Hugging Face Inference API (only used when embedding_provider=huggingface_api).
    huggingface_api_key: str = Field(default="")
    embedding_api_url: str = Field(
        default="https://api-inference.huggingface.co/pipeline/feature-extraction"
    )

    # ---- Matching (§11, M4) ----
    match_semantic_weight: float = Field(default=0.5)
    match_skill_weight: float = Field(default=0.3)
    match_experience_weight: float = Field(default=0.2)

    # ---- API ----
    frontend_origin: str = Field(default="https://arip-f227.vercel.app")
    cors_origins: str = Field(default="http://localhost:3000,https://arip-f227.vercel.app")
    # Vercel gives every preview/branch deployment its own unique URL
    # (https://<project>-<hash>-<team>.vercel.app) that changes on every
    # push — a static `cors_origins` list can never enumerate them all, so
    # CORSMiddleware's allow_origin_regex covers the whole pattern for this
    # project instead. Empty disables it (only cors_origin_list applies).
    cors_origin_regex: str = Field(
        default=r"^https://arip-f227-[a-zA-Z0-9]+-shaces-projects\.vercel\.app$"
    )

    # ---- Auth / JWT (§14, M1) ----
    # NOTE: override jwt_secret in every real environment via env var.
    jwt_secret: str = Field(default="dev-insecure-change-me")
    jwt_algorithm: str = Field(default="HS256")
    access_token_ttl_minutes: int = Field(default=15)
    refresh_token_ttl_days: int = Field(default=7)

    # ---- Refresh-token cookie (§14) ----
    refresh_cookie_name: str = Field(default="tip_refresh")
    cookie_secure: bool = Field(default=False)  # True behind HTTPS in prod
    cookie_domain: str | None = Field(default=None)
    cookie_samesite: str = Field(default="strict")

    # ---- Rate limiting ----
    # In-process memory storage — adequate for a single-instance/serverless
    # deployment (Vercel); resets per cold start.
    rate_limit_storage_uri: str = Field(default="memory://")
    rate_limit_auth: str = Field(default="10/minute")

    @property
    def cors_origin_list(self) -> list[str]:
        """CORS origins as a list (env supplies a comma-separated string)."""
        origins = [*self.cors_origins.split(","), self.frontend_origin]
        normalized: list[str] = []
        for origin in origins:
            value = origin.strip().rstrip("/")
            if value and value not in normalized:
                normalized.append(value)
        return normalized

    @property
    def refresh_cookie_path(self) -> str:
        """Scope the refresh cookie to the refresh endpoint only."""
        return "/api/v1/auth"

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    """Cached settings accessor — one Settings instance per process."""
    return Settings()
