"""Role repository (§4)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.rbac import Role
from app.repositories.base import BaseRepository


class RoleRepository(BaseRepository):
    async def get_by_name(self, name: str) -> Role | None:
        result = await self.session.execute(
            select(Role).options(selectinload(Role.permissions)).where(Role.name == name)
        )
        return result.scalar_one_or_none()
