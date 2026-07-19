"""Document parser (§9, §10) — text extraction + structured extraction.

Resume side: PDF/DOCX/TXT/image extraction with OCR fallback, and
dictionary-based structured/skill extraction. Job descriptions (§10) reuse
`SkillDictionary`/`guess_years_experience` directly rather than a parallel
pipeline — see app.services.job_service.
"""

from app.ml.parser.base import (
    ExtractedText,
    MatchedSkill,
    StructuredResume,
    UnsupportedDocumentTypeError,
)
from app.ml.parser.extract import extract_text
from app.ml.parser.structured import SkillDictionary, extract_structured, guess_years_experience

__all__ = [
    "ExtractedText",
    "MatchedSkill",
    "SkillDictionary",
    "StructuredResume",
    "UnsupportedDocumentTypeError",
    "extract_structured",
    "extract_text",
    "guess_years_experience",
]
