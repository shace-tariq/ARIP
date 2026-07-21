"""Parser data types.

This module is dependency-free so services can import parser contracts without
pulling native PDF/OCR libraries into FastAPI startup.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


class UnsupportedDocumentTypeError(Exception):
    """Raised when a file type is not supported."""


class DocumentExtractionDependencyError(RuntimeError):
    """Raised when a supported file needs an optional parser/OCR dependency."""


@dataclass(frozen=True)
class ExtractedText:
    text: str
    used_ocr: bool = False


@runtime_checkable
class TextExtractor(Protocol):
    async def extract(self, data: bytes, filename: str) -> ExtractedText: ...


@dataclass(frozen=True)
class MatchedSkill:
    canonical_name: str
    evidence: str
    source: str = "extracted"


@dataclass(frozen=True)
class StructuredResume:
    """Output of heuristic/dictionary structured resume extraction."""

    full_name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    years_experience: int | None = None
    current_title: str = ""
    summary: str = ""
    skills: list[MatchedSkill] = field(default_factory=list)
    parse_confidence: float = 0.0
    used_ocr: bool = False
