"""Parser data types (§9).

Kept dependency-free so the rest of the pipeline (structured extraction,
worker orchestration, tests) can import these without pulling in PyMuPDF/
pytesseract/python-docx.
"""

from __future__ import annotations

from dataclasses import dataclass, field


class UnsupportedDocumentTypeError(Exception):
    """Raised when a file's type cannot be extracted (§9 step 1)."""


@dataclass(frozen=True)
class ExtractedText:
    text: str
    used_ocr: bool = False


@dataclass(frozen=True)
class MatchedSkill:
    canonical_name: str
    evidence: str
    source: str = "extracted"


@dataclass(frozen=True)
class StructuredResume:
    """Output of §9 step 4 (heuristic/dictionary extraction, no LLM in M2)."""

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
