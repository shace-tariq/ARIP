"""Candidate-skill link (§6) — many-to-many with match evidence.

Composite primary key (candidate_id, skill_id) per §6; unlike the RBAC
association tables this carries extra columns (proficiency, evidence,
source), so it is mapped as a full entity rather than a plain `Table`.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Final

from sqlalchemy import ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.candidate import Candidate
    from app.models.skill import Skill

SOURCE_EXTRACTED: Final = "extracted"
SOURCE_INFERRED: Final = "inferred"


class CandidateSkill(TimestampMixin, Base):
    __tablename__ = "candidate_skills"

    candidate_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("candidates.id", ondelete="CASCADE"), primary_key=True
    )
    skill_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True
    )
    proficiency: Mapped[str | None] = mapped_column(String(32), default=None)
    evidence: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(16), default=SOURCE_EXTRACTED, nullable=False)

    candidate: Mapped[Candidate] = relationship(back_populates="skills")
    skill: Mapped[Skill] = relationship(back_populates="candidate_links", lazy="selectin")
