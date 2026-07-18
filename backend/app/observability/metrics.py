"""Prometheus metrics endpoint (§28).

M0 exposes process/default metrics plus a request counter, giving the
`/metrics` scrape target promised in the architecture. Domain metrics
(token usage, cost, cache hit ratio, worker time) are registered here in
later milestones.
"""

from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from starlette.requests import Request
from starlette.responses import Response

http_requests_total = Counter(
    "tip_http_requests_total",
    "Total HTTP requests handled by the API.",
    labelnames=("method", "path", "status"),
)


async def metrics_endpoint(_: Request) -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
