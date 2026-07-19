"""Skill dictionary (§6) — normalized skills used for candidate/job matching.

`aliases` is stored as JSON (list[str]) rather than a Postgres text[] array
so the same model runs unmodified against SQLite in hermetic tests — the
same portability trade-off already used for `candidate.structured` and
`audit_log.event_metadata`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.candidate_skill import CandidateSkill


class Skill(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "skills"

    canonical_name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list)
    category: Mapped[str] = mapped_column(String(100), default="")

    candidate_links: Mapped[list[CandidateSkill]] = relationship(back_populates="skill")
