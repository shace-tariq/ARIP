"""Standard API response envelope (§15).

Successful responses are wrapped as ``{"data": <payload>, "meta": {...}}``
for a consistent client contract. Errors remain RFC 9457 ``problem+json``
(see app.core.errors), so clients branch cleanly on shape.
"""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel

from app.observability.trace import get_trace_id

T = TypeVar("T")


class Meta(BaseModel):
    trace_id: str | None = None


class Envelope(BaseModel, Generic[T]):
    data: T
    meta: Meta = Meta()


def envelope(data: T) -> Envelope[T]:
    """Wrap a payload in the standard envelope, stamping the current trace id."""
    return Envelope(data=data, meta=Meta(trace_id=get_trace_id() or None))
