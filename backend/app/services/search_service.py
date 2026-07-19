"""Semantic search service (§7) — top-k resumes for a job description.

Looks up the job's stored "full" embedding (computed once at job creation,
§10) and ranks candidates in the same organization by cosine similarity
against their "full" resume embedding (§7's `ResumeEmbeddingRepository`
picks the pgvector-native path in Postgres, brute-force Python in tests).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.candidate import Candidate
from app.models.job_embedding import CHUNK_FULL as JOB_CHUNK_FULL
from app.models.resume_embedding import CHUNK_FULL as RESUME_CHUNK_FULL
from app.repositories.candidate import CandidateRepository
from app.repositories.job import JobRepository
from app.repositories.resume_embedding import ResumeEmbeddingRepository


@dataclass(frozen=True)
class RankedCandidate:
    candidate: Candidate
    score: float


class JobNotEmbeddedError(Exception):
    """The job exists but has no "full" embedding (should not happen; created
    atomically with the job — defensive guard for e.g. a partial migration)."""


class SearchService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.jobs = JobRepository(session)
        self.candidates = CandidateRepository(session)
        self.embeddings = ResumeEmbeddingRepository(session)

    async def search_by_job(
        self, *, org_id: uuid.UUID, job_id: uuid.UUID, limit: int
    ) -> list[RankedCandidate] | None:
        job = await self.jobs.get_by_id(org_id, job_id)
        if job is None:
            return None

        full_embedding = next(
            (e.embedding for e in job.embeddings if e.chunk_type == JOB_CHUNK_FULL), None
        )
        if full_embedding is None:
            raise JobNotEmbeddedError(str(job_id))

        hits = await self.embeddings.search_similar(
            org_id, full_embedding, chunk_type=RESUME_CHUNK_FULL, limit=limit
        )
        candidates_by_id = {
            c.id: c
            for c in await self.candidates.list_by_ids(org_id, [h.candidate_id for h in hits])
        }
        return [
            RankedCandidate(candidate=candidates_by_id[h.candidate_id], score=h.score)
            for h in hits
            if h.candidate_id in candidates_by_id
        ]
