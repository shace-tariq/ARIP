"""Resume model (§6, §9) — the uploaded document and its parse lifecycle.

Status transitions: uploaded -> parsing -> parsed | failed. `file_hash`
(sha256 of the raw bytes) enables upload dedup/idempotency per §9.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Final

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.candidate import Candidate

STATUS_UPLOADED: Final = "uploaded"
STATUS_PARSING: Final = "parsing"
STATUS_PARSED: Final = "parsed"
STATUS_FAILED: Final = "failed"


class Resume(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resumes"

    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), default=STATUS_UPLOADED, nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, default="")
    text_char_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    used_ocr: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    error_message: Mapped[str] = mapped_column(String(1024), default="")

    candidate: Mapped[Candidate | None] = relationship(
        back_populates="resume", uselist=False, cascade="all, delete-orphan"
    )
