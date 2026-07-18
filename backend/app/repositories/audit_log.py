"""Audit-log repository (§13)."""

from __future__ import annotations

import uuid
from typing import Any

from app.models.audit_log import AuditLog
from app.repositories.base import BaseRepository


class AuditLogRepository(BaseRepository):
    async def record(
        self,
        *,
        action: str,
        user_id: uuid.UUID | None = None,
        org_id: uuid.UUID | None = None,
        entity_type: str = "",
        entity_id: str = "",
        ip_address: str = "",
        user_agent: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.session.add(
            AuditLog(
                action=action,
                user_id=user_id,
                org_id=org_id,
                entity_type=entity_type,
                entity_id=entity_id,
                ip_address=ip_address[:64],
                user_agent=user_agent[:512],
                event_metadata=metadata or {},
            )
        )
