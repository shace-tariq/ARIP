"""Skill dictionary repository (§4, §9 step 5).

M2 treats the skills dictionary as static (seeded by migration); this
repository only reads it to build the in-memory `SkillDictionary` used by
the structured-extraction stage.
"""

from __future__ import annotations

from sqlalchemy import select

from app.models.skill import Skill
from app.repositories.base import BaseRepository


class SkillRepository(BaseRepository):
    async def list_all(self) -> list[Skill]:
        result = await self.session.execute(select(Skill))
        return list(result.scalars().all())

    async def get_by_canonical_name(self, canonical_name: str) -> Skill | None:
        result = await self.session.execute(
            select(Skill).where(Skill.canonical_name == canonical_name)
        )
        return result.scalar_one_or_none()
