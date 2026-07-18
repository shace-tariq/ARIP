"""Repository base classes (§4).

`OrgScopedRepository` bakes tenant isolation into the data layer: every read
it exposes is filtered by `org_id`, so a service cannot accidentally query
across organizations. This is the enforcement point for organization-aware
queries (a client-supplied id is never trusted directly).
"""

from __future__ import annotations

import uuid
from typing import Generic, TypeVar

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

from app.db.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session


class OrgScopedRepository(BaseRepository, Generic[ModelT]):
    """Repository whose queries are always constrained to one organization."""

    model: type[ModelT]

    def _scoped(self, org_id: uuid.UUID) -> Select[tuple[ModelT]]:
        return select(self.model).where(self.model.org_id == org_id)  # type: ignore[attr-defined]
