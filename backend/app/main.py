"""FastAPI application factory (§4).

Wires together configuration, structured logging, the Trace-ID middleware,
CORS, exception handlers, the metrics endpoint, health probes, and the
versioned API router. Business routers are added in later milestones.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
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

    # Human-readable console logs in dev; JSON everywhere else.
    configure_logging(settings.log_level, json_output=settings.is_production)

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="Talent Intelligence Platform API (M0 walking skeleton).",
        lifespan=lifespan,
    )

    # Trace-ID must be outermost so every downstream log line carries it.
    app.add_middleware(TraceIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    # Root-level operational endpoints (§16).
    app.include_router(health_router)
    app.add_route("/metrics", metrics_endpoint)

    # Versioned API surface.
    app.include_router(api_router, prefix="/api/v1")

    return app


app = create_app()
