"""Resume repository."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models.resume import Resume
from app.repositories.base import OrgScopedRepository


class ResumeRepository(OrgScopedRepository[Resume]):
    model = Resume

    async def get_by_id(self, org_id: uuid.UUID, resume_id: uuid.UUID) -> Resume | None:
        result = await self.session.execute(self._scoped(org_id).where(Resume.id == resume_id))
        return result.scalar_one_or_none()

    async def get_by_hash(self, org_id: uuid.UUID, file_hash: str) -> Resume | None:
        result = await self.session.execute(
            self._scoped(org_id).where(Resume.file_hash == file_hash)
        )
        return result.scalar_one_or_none()

    async def list_recent(self, org_id: uuid.UUID, *, limit: int, offset: int) -> list[Resume]:
        result = await self.session.execute(
            select(Resume)
            .where(Resume.org_id == org_id)
            .order_by(Resume.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all())

    def add(self, resume: Resume) -> None:
        self.session.add(resume)

    async def delete(self, resume: Resume) -> None:
        await self.session.delete(resume)
