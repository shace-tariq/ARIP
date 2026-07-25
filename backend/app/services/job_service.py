"""Job description service (§10, Milestone 2 job management) — CRUD + embed.

Embedding a job description is a single short text, so it happens inline
(synchronously) rather than via the background worker (§21's "light,
cached inference... may run in the API" guidance) — unlike resumes, which
can be large documents needing OCR and are explicitly required to embed in
the worker.

`raw_text` (consumed unchanged by `SearchService`/`MatchService` via
`SkillDictionary.match()`/`guess_years_experience()`) is composed
server-side from the structured job fields rather than accepted directly
from API callers — this is the only thing that changed for those
downstream consumers; their own code is untouched.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.embedder import get_embedder
from app.models.job import Job
from app.models.job_embedding import CHUNK_FULL, JobEmbedding
from app.repositories.job import JobRepository


@dataclass(frozen=True)
class JobFields:
    title: str
    department: str = ""
    description: str = ""
    required_skills: list[str] = field(default_factory=list)
    preferred_skills: list[str] = field(default_factory=list)
    minimum_experience: int | None = None
    education: str = ""
    employment_type: str = ""
    location: str = ""
    salary_range: str = ""


def _compose_raw_text(fields: JobFields) -> str:
    """Build the internal text blob embeddings/skill/years matching read.

    Kept as plain, greppable lines (not JSON) so `SkillDictionary.match()`
    and `guess_years_experience()` — both regex/keyword based — see the
    same kind of free-form text they already handle for resumes.
    """
    lines = [fields.title]
    if fields.department:
        lines.append(f"Department: {fields.department}")
    if fields.employment_type:
        lines.append(f"Employment type: {fields.employment_type}")
    if fields.location:
        lines.append(f"Location: {fields.location}")
    if fields.minimum_experience is not None:
        lines.append(f"Minimum experience: {fields.minimum_experience} years")
    if fields.education:
        lines.append(f"Education: {fields.education}")
    if fields.description:
        lines.append(fields.description)
    if fields.required_skills:
        lines.append("Required skills: " + ", ".join(fields.required_skills))
    if fields.preferred_skills:
        lines.append("Preferred skills: " + ", ".join(fields.preferred_skills))
    return "\n".join(lines)


def _apply_fields(job: Job, fields: JobFields) -> None:
    job.title = fields.title
    job.department = fields.department
    job.description = fields.description
    job.required_skills = fields.required_skills
    job.preferred_skills = fields.preferred_skills
    job.minimum_experience = fields.minimum_experience
    job.education = fields.education
    job.employment_type = fields.employment_type
    job.location = fields.location
    job.salary_range = fields.salary_range


class JobService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.jobs = JobRepository(session)

    async def create(self, *, org_id: uuid.UUID, created_by: uuid.UUID, fields: JobFields) -> Job:
        raw_text = _compose_raw_text(fields)
        embedder = get_embedder()
        vectors = await embedder.embed([raw_text])

        job = Job(org_id=org_id, created_by=created_by, raw_text=raw_text)
        _apply_fields(job, fields)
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

    async def update(
        self, *, org_id: uuid.UUID, job_id: uuid.UUID, fields: JobFields
    ) -> Job | None:
        job = await self.jobs.get_by_id(org_id, job_id)
        if job is None:
            return None

        raw_text = _compose_raw_text(fields)
        _apply_fields(job, fields)
        job.raw_text = raw_text

        embedder = get_embedder()
        vectors = await embedder.embed([raw_text])
        full_embedding = next((e for e in job.embeddings if e.chunk_type == CHUNK_FULL), None)
        if full_embedding is not None:
            full_embedding.content = raw_text
            full_embedding.embedding = vectors[0]
            full_embedding.model_version = embedder.model_name
        else:
            job.embeddings.append(
                JobEmbedding(
                    chunk_type=CHUNK_FULL,
                    content=raw_text,
                    embedding=vectors[0],
                    model_version=embedder.model_name,
                )
            )

        await self.session.commit()
        return job

    async def delete(self, org_id: uuid.UUID, job_id: uuid.UUID) -> bool:
        job = await self.jobs.get_by_id(org_id, job_id)
        if job is None:
            return False
        await self.jobs.delete(job)
        await self.session.commit()
        return True

    async def get(self, org_id: uuid.UUID, job_id: uuid.UUID) -> Job | None:
        return await self.jobs.get_by_id(org_id, job_id)

    async def list_jobs(
        self, org_id: uuid.UUID, *, limit: int, offset: int, search: str | None
    ) -> tuple[list[Job], int]:
        items = await self.jobs.list_paginated(org_id, limit=limit, offset=offset, search=search)
        total = await self.jobs.count(org_id, search=search)
        return items, total
