"""Match result repository (§11, M4)."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models.match_result import MatchResult
from app.repositories.base import BaseRepository


class MatchResultRepository(BaseRepository):
    async def get(self, job_id: uuid.UUID, candidate_id: uuid.UUID) -> MatchResult | None:
        result = await self.session.execute(
            select(MatchResult).where(
                MatchResult.job_id == job_id, MatchResult.candidate_id == candidate_id
            )
        )
        return result.scalar_one_or_none()

    def add(self, match: MatchResult) -> None:
        self.session.add(match)
