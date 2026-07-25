"""Candidate repository (§4, §9)."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models.candidate import Candidate
from app.repositories.base import OrgScopedRepository


class CandidateRepository(OrgScopedRepository[Candidate]):
    model = Candidate

    async def get_by_id(self, org_id: uuid.UUID, candidate_id: uuid.UUID) -> Candidate | None:
        """Organization-scoped fetch — never leaks candidates across tenants."""
        result = await self.session.execute(
            self._scoped(org_id).where(Candidate.id == candidate_id)
        )
        return result.scalar_one_or_none()

    async def get_by_resume_id(self, resume_id: uuid.UUID) -> Candidate | None:
        result = await self.session.execute(
            select(Candidate).where(Candidate.resume_id == resume_id)
        )
        return result.scalar_one_or_none()

    async def list_by_ids(self, org_id: uuid.UUID, ids: list[uuid.UUID]) -> list[Candidate]:
        """Organization-scoped bulk fetch, used to hydrate search results."""
        if not ids:
            return []
        result = await self.session.execute(self._scoped(org_id).where(Candidate.id.in_(ids)))
        return list(result.scalars().all())

    def add(self, candidate: Candidate) -> None:
        self.session.add(candidate)

    async def delete(self, candidate: Candidate) -> None:
        await self.session.delete(candidate)
