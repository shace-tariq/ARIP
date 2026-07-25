"""Job repository (§4, §10, Milestone 2 job management).

Job embeddings are persisted via the `Job.embeddings` relationship directly
(no separate repository) — the API embeds a job once at creation time and
re-embeds it on update (§ job_service).
"""

from __future__ import annotations

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload
from sqlalchemy.sql import Select

from app.models.job import Job
from app.repositories.base import OrgScopedRepository


class JobRepository(OrgScopedRepository[Job]):
    model = Job

    async def get_by_id(self, org_id: uuid.UUID, job_id: uuid.UUID) -> Job | None:
        result = await self.session.execute(
            self._scoped(org_id).where(Job.id == job_id).options(selectinload(Job.embeddings))
        )
        return result.scalar_one_or_none()

    def add(self, job: Job) -> None:
        self.session.add(job)

    async def delete(self, job: Job) -> None:
        await self.session.delete(job)

    def _filtered(self, org_id: uuid.UUID, search: str | None) -> Select[tuple[Job]]:
        stmt = self._scoped(org_id)
        if search:
            pattern = f"%{search}%"
            stmt = stmt.where(
                or_(
                    Job.title.ilike(pattern),
                    Job.department.ilike(pattern),
                    Job.location.ilike(pattern),
                )
            )
        return stmt

    async def list_paginated(
        self, org_id: uuid.UUID, *, limit: int, offset: int, search: str | None
    ) -> list[Job]:
        stmt = self._filtered(org_id, search).order_by(Job.created_at.desc())
        result = await self.session.execute(stmt.offset(offset).limit(limit))
        return list(result.scalars().all())

    async def count(self, org_id: uuid.UUID, *, search: str | None) -> int:
        stmt = select(func.count()).select_from(self._filtered(org_id, search).subquery())
        result = await self.session.execute(stmt)
        return int(result.scalar_one())
