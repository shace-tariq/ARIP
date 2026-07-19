"""Application error types and global exception handling (§4, §15).

Domain code raises `AppError` subclasses; the registered handler maps them
to RFC 9457 `application/problem+json` responses. Unexpected exceptions are
logged with the request's trace_id and returned as a generic 500 so internal
details never leak to clients.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.logging import get_logger

logger = get_logger(__name__)

_PROBLEM_JSON = "application/problem+json"


class AppError(Exception):
    """Base class for expected, mapped application errors."""

    status_code: int = 500
    title: str = "Internal Server Error"
    code: str = "internal_error"

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail or self.title
        super().__init__(self.detail)


class AuthenticationError(AppError):
    status_code = 401
    title = "Unauthorized"
    code = "unauthorized"


class PermissionDeniedError(AppError):
    status_code = 403
    title = "Forbidden"
    code = "forbidden"


class ConflictError(AppError):
    status_code = 409
    title = "Conflict"
    code = "conflict"


class NotFoundError(AppError):
    status_code = 404
    title = "Not Found"
    code = "not_found"


class UnsupportedMediaTypeError(AppError):
    status_code = 415
    title = "Unsupported Media Type"
    code = "unsupported_media_type"


class PayloadTooLargeError(AppError):
    status_code = 413
    title = "Payload Too Large"
    code = "payload_too_large"


def _problem(request: Request, status: int, title: str, code: str, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        media_type=_PROBLEM_JSON,
        content={
            "type": f"about:blank#{code}",
            "title": title,
            "status": status,
            "detail": detail,
            "code": code,
            "instance": str(request.url.path),
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return _problem(request, exc.status_code, exc.title, exc.code, exc.detail)

    @app.exception_handler(Exception)
    async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled_exception", error=str(exc), path=request.url.path)
        return _problem(
            request,
            500,
            "Internal Server Error",
            "internal_error",
            "An unexpected error occurred.",
        )
