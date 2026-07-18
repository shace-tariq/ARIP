"""Trace-ID middleware (§28).

Assigns every inbound request a trace id (honouring an inbound
`X-Request-ID`/`X-Trace-ID` header if present, so a caller-supplied id
survives across service hops). The id is:

  * stored in a contextvar for programmatic access,
  * bound into structlog's contextvars so every log line carries it,
  * echoed back on the response as `X-Trace-ID`.

Later milestones propagate this same id into arq worker jobs and the
Generation Engine so a single recruiter action is traceable end-to-end.
"""

from __future__ import annotations

import uuid
from contextvars import ContextVar

import structlog
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

_trace_id_ctx: ContextVar[str] = ContextVar("trace_id", default="")

TRACE_HEADER = "X-Trace-ID"
_INBOUND_HEADERS = ("x-trace-id", "x-request-id")


def get_trace_id() -> str:
    """Return the current request's trace id (empty string if unset)."""
    return _trace_id_ctx.get()


class TraceIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        trace_id = ""
        for header in _INBOUND_HEADERS:
            if value := request.headers.get(header):
                trace_id = value
                break
        if not trace_id:
            trace_id = uuid.uuid4().hex

        token = _trace_id_ctx.set(trace_id)
        structlog.contextvars.bind_contextvars(trace_id=trace_id)
        try:
            response = await call_next(request)
        finally:
            structlog.contextvars.unbind_contextvars("trace_id")
            _trace_id_ctx.reset(token)

        response.headers[TRACE_HEADER] = trace_id
        return response
