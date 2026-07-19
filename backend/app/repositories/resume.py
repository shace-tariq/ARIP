"""Resume repository (§4, §9)."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models.resume import Resume
from app.repositories.base import OrgScopedRepository


class ResumeRepository(OrgScopedRepository[Resume]):
    model = Resume

    async def get_by_id(self, org_id: uuid.UUID, resume_id: uuid.UUID) -> Resume | None:
        """Organization-scoped fetch — never leaks resumes across tenants."""
        result = await self.session.execute(self._scoped(org_id).where(Resume.id == resume_id))
        return result.scalar_one_or_none()

    async def get_by_id_unscoped(self, resume_id: uuid.UUID) -> Resume | None:
        """Fetch by id without org scoping — for worker use (job payload is trusted)."""
        result = await self.session.execute(select(Resume).where(Resume.id == resume_id))
        return result.scalar_one_or_none()

    async def get_by_hash(self, org_id: uuid.UUID, file_hash: str) -> Resume | None:
        """Dedup lookup (§9 design point: idempotent re-upload by file_hash)."""
        result = await self.session.execute(
            self._scoped(org_id).where(Resume.file_hash == file_hash)
        )
        return result.scalar_one_or_none()

    def add(self, resume: Resume) -> None:
        self.session.add(resume)
