"""FastAPI application factory (§4).

Wires together configuration, structured logging, the Trace-ID middleware,
security headers, CORS, rate limiting, exception handlers, the metrics
endpoint, health probes, and the versioned API router.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from app import __version__
from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import SecurityHeadersMiddleware
from app.core.rate_limit import limiter
from app.observability.metrics import metrics_endpoint
from app.observability.trace import TraceIDMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger = get_logger(__name__)
    settings = get_settings()
    logger.info(
        "app.startup",
        environment=settings.environment,
        generation_provider=settings.generation_provider,
    )
    yield
    logger.info("app.shutdown")


def create_app() -> FastAPI:
    settings = get_settings()

    # Fail fast rather than silently signing production tokens with the
    # publicly-known dev default secret.
    if settings.is_production and settings.jwt_secret == "dev-insecure-change-me":
        raise RuntimeError(
            "JWT_SECRET is still the insecure development default in a "
            "production environment. Set a random 32+ byte JWT_SECRET."
        )

    # Human-readable console logs in dev; JSON everywhere else.
    configure_logging(settings.log_level, json_output=settings.is_production)

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="Talent Intelligence Platform API.",
        lifespan=lifespan,
    )

    # Rate limiting (slowapi): attach the limiter and its error handler.
    app.state.limiter = limiter

    @app.exception_handler(RateLimitExceeded)
    async def _rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        return JSONResponse(
            status_code=429,
            media_type="application/problem+json",
            content={
                "type": "about:blank#rate_limited",
                "title": "Too Many Requests",
                "status": 429,
                "detail": "Rate limit exceeded. Please retry later.",
                "code": "rate_limited",
            },
        )

    # Middleware order: last added runs first. Trace-ID must be outermost so
    # every downstream log line and response carries the id.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        # Covers Vercel's per-deployment preview URLs, which change on every
        # push and can't be listed exactly in cors_origin_list (see its
        # docstring in app.core.config).
        allow_origin_regex=settings.cors_origin_regex or None,
        allow_credentials=True,  # required so the browser sends the refresh cookie
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(TraceIDMiddleware)

    register_exception_handlers(app)

    # Root-level operational endpoints (§16).
    app.include_router(health_router)
    app.add_route("/metrics", metrics_endpoint)

    # Versioned API surface.
    app.include_router(api_router, prefix="/api/v1")

    return app


app = create_app()
