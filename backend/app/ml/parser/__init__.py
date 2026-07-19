"""Document parser (§9, §10) — text extraction + structured extraction.

M2 implements the resume side: PDF/DOCX/TXT/image extraction with OCR
fallback, and dictionary-based structured/skill extraction. JD parsing
(§10) is implemented in a later milestone.
"""

from app.ml.parser.base import (
    ExtractedText,
    MatchedSkill,
    StructuredResume,
    UnsupportedDocumentTypeError,
)
from app.ml.parser.extract import extract_text
from app.ml.parser.structured import SkillDictionary, extract_structured

__all__ = [
    "ExtractedText",
    "MatchedSkill",
    "SkillDictionary",
    "StructuredResume",
    "UnsupportedDocumentTypeError",
    "extract_structured",
    "extract_text",
]
