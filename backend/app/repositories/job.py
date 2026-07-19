"""Job repository (§4, §10).

Job embeddings are persisted via the `Job.embeddings` relationship directly
(no separate repository) — there is no search-over-jobs use case in this
milestone, only jobs-as-query-side (§9 worker embeds candidates; the API
embeds a job once at creation time).
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import selectinload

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
