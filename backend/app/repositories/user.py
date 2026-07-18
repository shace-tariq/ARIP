"""User repository (§4).

Reads eagerly load roles→permissions so the service/authz layer can compute
effective permissions without lazy-load surprises in async context.
"""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload
from sqlalchemy.sql import Select

from app.models.rbac import Role
from app.models.user import User
from app.repositories.base import OrgScopedRepository


class UserRepository(OrgScopedRepository[User]):
    model = User

    def _with_roles(self, stmt: Select[tuple[User]]) -> Select[tuple[User]]:
        # Eager-load roles→permissions and the profile so effective permissions
        # and response fields can be read in sync context (token building,
        # serialization) without triggering a lazy load outside the async
        # greenlet.
        return stmt.options(
            selectinload(User.roles).selectinload(Role.permissions),
            selectinload(User.profile),
        )

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        result = await self.session.execute(
            self._with_roles(select(User).where(User.id == user_id))
        )
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        result = await self.session.execute(
            self._with_roles(select(User).where(User.email == email.lower()))
        )
        return result.scalar_one_or_none()

    async def email_exists(self, email: str) -> bool:
        result = await self.session.execute(
            select(func.count()).select_from(User).where(User.email == email.lower())
        )
        return bool(result.scalar_one())

    async def list_by_org(self, org_id: uuid.UUID) -> list[User]:
        """Organization-scoped listing — never leaks users across tenants."""
        result = await self.session.execute(self._with_roles(self._scoped(org_id)))
        return list(result.scalars().all())

    def add(self, user: User) -> None:
        self.session.add(user)
