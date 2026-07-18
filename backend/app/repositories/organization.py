"""Organization repository (§4)."""

from __future__ import annotations

import re

from sqlalchemy import func, select

from app.models.organization import Organization
from app.repositories.base import BaseRepository


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "org"


class OrganizationRepository(BaseRepository):
    async def create(self, name: str) -> Organization:
        org = Organization(name=name, slug=await self._unique_slug(name))
        self.session.add(org)
        await self.session.flush()
        return org

    async def _unique_slug(self, name: str) -> str:
        base = slugify(name)
        candidate = base
        i = 1
        while await self._slug_exists(candidate):
            i += 1
            candidate = f"{base}-{i}"
        return candidate

    async def _slug_exists(self, slug: str) -> bool:
        result = await self.session.execute(
            select(func.count()).select_from(Organization).where(Organization.slug == slug)
        )
        return bool(result.scalar_one())
