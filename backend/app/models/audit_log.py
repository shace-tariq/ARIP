"""Audit log (§13) — durable record of security-relevant actions.

Written on register, login (success/failure), logout, refresh, and
refresh-token reuse detection. `user_id`/`org_id` are nullable because some
events (e.g. a failed login for an unknown email) have no authenticated user.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import JSON, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class AuditLog(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "audit_logs"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), default=None, index=True
    )
    org_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None, index=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(100), default="")
    entity_id: Mapped[str] = mapped_column(String(64), default="")
    ip_address: Mapped[str] = mapped_column(String(64), default="")
    user_agent: Mapped[str] = mapped_column(String(512), default="")
    event_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
