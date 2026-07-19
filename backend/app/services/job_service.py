"""Job description service (§10) — create + embed.

Embedding a job description is a single short text, so it happens inline
(synchronously) rather than via the background worker (§21's "light,
cached inference... may run in the API" guidance) — unlike resumes, which
can be large documents needing OCR and are explicitly required to embed in
the worker.
"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.embedder import get_embedder
from app.models.job import Job
from app.models.job_embedding import CHUNK_FULL, JobEmbedding
from app.repositories.job import JobRepository


class JobService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.jobs = JobRepository(session)

    async def create(
        self, *, org_id: uuid.UUID, created_by: uuid.UUID, title: str, raw_text: str
    ) -> Job:
        embedder = get_embedder()
        vectors = await embedder.embed([raw_text])

        job = Job(org_id=org_id, created_by=created_by, title=title, raw_text=raw_text)
        job.embeddings = [
            JobEmbedding(
                chunk_type=CHUNK_FULL,
                content=raw_text,
                embedding=vectors[0],
                model_version=embedder.model_name,
            )
        ]
        self.jobs.add(job)
        await self.session.commit()
        return job

    async def get(self, org_id: uuid.UUID, job_id: uuid.UUID) -> Job | None:
        return await self.jobs.get_by_id(org_id, job_id)
