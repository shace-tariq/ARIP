"""Resume embedding repository (§7) — persistence + similarity search.

`search_similar` is dialect-aware: on PostgreSQL it issues a native pgvector
`ORDER BY embedding <=> :query LIMIT k` query (HNSW-indexable, the "real"
implementation). On any other dialect (SQLite, hermetic tests only —
Alembic migrations never target SQLite) it falls back to a Python
brute-force cosine ranking over the org's embeddings, so tests stay fast
and dependency-free without silently testing the wrong code path in prod.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import Float, delete, select

from app.ml.embedder.base import cosine_similarity
from app.models.candidate import Candidate
from app.models.resume_embedding import ResumeEmbedding
from app.repositories.base import BaseRepository


@dataclass(frozen=True)
class SimilarityHit:
    candidate_id: uuid.UUID
    score: float


class ResumeEmbeddingRepository(BaseRepository):
    async def replace_for_candidate(
        self, candidate_id: uuid.UUID, embeddings: list[ResumeEmbedding]
    ) -> None:
        """Replace all embedding rows for a candidate (re-parse/re-embed)."""
        await self.session.execute(
            delete(ResumeEmbedding).where(ResumeEmbedding.candidate_id == candidate_id)
        )
        self.session.add_all(embeddings)

    async def search_similar(
        self, org_id: uuid.UUID, query_vector: list[float], *, chunk_type: str, limit: int
    ) -> list[SimilarityHit]:
        if self.session.bind is not None and self.session.bind.dialect.name == "postgresql":
            return await self._search_postgres(org_id, query_vector, chunk_type, limit)
        return await self._search_python_fallback(org_id, query_vector, chunk_type, limit)

    async def _search_postgres(
        self, org_id: uuid.UUID, query_vector: list[float], chunk_type: str, limit: int
    ) -> list[SimilarityHit]:
        # pgvector's cosine-distance operator, applied via .op() rather than
        # a comparator method so it works through the EmbeddingVector
        # TypeDecorator without a custom comparator_factory (§7). The
        # explicit return_type=Float is required: without it SQLAlchemy
        # infers the result type from the left operand (a vector column)
        # and tries to decode the scalar distance as a vector.
        distance = ResumeEmbedding.embedding.op("<=>", return_type=Float)(query_vector).label(
            "distance"
        )
        stmt = (
            select(ResumeEmbedding.candidate_id, distance)
            .join(Candidate, Candidate.id == ResumeEmbedding.candidate_id)
            .where(Candidate.org_id == org_id, ResumeEmbedding.chunk_type == chunk_type)
            .order_by(distance)
            .limit(limit)
        )
        rows = (await self.session.execute(stmt)).all()
        # pgvector cosine_distance = 1 - cosine_similarity.
        return [SimilarityHit(candidate_id=r.candidate_id, score=1 - r.distance) for r in rows]

    async def _search_python_fallback(
        self, org_id: uuid.UUID, query_vector: list[float], chunk_type: str, limit: int
    ) -> list[SimilarityHit]:
        stmt = (
            select(ResumeEmbedding.candidate_id, ResumeEmbedding.embedding)
            .join(Candidate, Candidate.id == ResumeEmbedding.candidate_id)
            .where(Candidate.org_id == org_id, ResumeEmbedding.chunk_type == chunk_type)
        )
        rows = (await self.session.execute(stmt)).all()
        scored = [
            SimilarityHit(
                candidate_id=r.candidate_id, score=cosine_similarity(query_vector, r.embedding)
            )
            for r in rows
        ]
        scored.sort(key=lambda hit: hit.score, reverse=True)
        return scored[:limit]
