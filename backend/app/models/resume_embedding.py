"""Resume embedding model (§7).

Multi-granularity chunks per candidate ("full", "summary", "skills" — the
sections M2's heuristic extraction actually produces). `model_version`
stamps every row so a future model swap never mixes vector spaces (§7).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Final

from sqlalchemy import DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import get_settings
from app.db.base import Base
from app.db.types import EmbeddingVector
from app.models.mixins import UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.candidate import Candidate

CHUNK_FULL: Final = "full"
CHUNK_SUMMARY: Final = "summary"
CHUNK_SKILLS: Final = "skills"


class ResumeEmbedding(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "resume_embeddings"

    candidate_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_type: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(
        EmbeddingVector(get_settings().embedding_dimension), nullable=False
    )
    model_version: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )

    candidate: Mapped[Candidate] = relationship(back_populates="embeddings")
