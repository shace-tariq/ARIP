"""Document parser public API.

The package initializer exports dependency-free parser contracts and
structured extraction helpers only. Local OCR/PDF dependencies are imported
lazily by app.ml.parser.extract when a resume upload actually needs them.
"""

from app.ml.parser.base import (
    DocumentExtractionDependencyError,
    ExtractedText,
    MatchedSkill,
    StructuredResume,
    TextExtractor,
    UnsupportedDocumentTypeError,
)
from app.ml.parser.service import (
    build_text_extractor,
    extract_document_text,
    get_text_extractor,
    reset_text_extractor,
)
from app.ml.parser.structured import SkillDictionary, extract_structured, guess_years_experience

__all__ = [
    "DocumentExtractionDependencyError",
    "ExtractedText",
    "MatchedSkill",
    "SkillDictionary",
    "StructuredResume",
    "TextExtractor",
    "UnsupportedDocumentTypeError",
    "build_text_extractor",
    "extract_document_text",
    "extract_structured",
    "get_text_extractor",
    "guess_years_experience",
    "reset_text_extractor",
]
