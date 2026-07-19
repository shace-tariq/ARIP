"""Unit tests for structured/skill extraction (§9 step 4-5, §8 secondary)."""

from __future__ import annotations

from app.ml.parser.structured import SkillDictionary, extract_structured

_DICTIONARY = SkillDictionary(
    [
        ("Python", ["py"]),
        ("SQL", []),
        ("AWS", ["amazon web services"]),
        ("Docker", []),
        ("C#", ["csharp"]),
    ]
)

_RESUME_TEXT = """Jane Doe
jane.doe@example.com
(555) 123-4567

Summary
Senior backend engineer with 6 years of experience building APIs.

Skills
Python, SQL, AWS, Docker
"""


def test_extract_structured_finds_identity_fields() -> None:
    result = extract_structured(_RESUME_TEXT, _DICTIONARY, used_ocr=False)
    assert result.full_name == "Jane Doe"
    assert result.email == "jane.doe@example.com"
    assert "555" in result.phone
    assert result.years_experience == 6


def test_extract_structured_matches_skills_with_evidence() -> None:
    result = extract_structured(_RESUME_TEXT, _DICTIONARY, used_ocr=False)
    names = {s.canonical_name for s in result.skills}
    assert names == {"Python", "SQL", "AWS", "Docker"}
    for skill in result.skills:
        assert skill.source == "extracted"
        assert skill.evidence


def test_skill_dictionary_matches_aliases_case_insensitively() -> None:
    text = "Experience with PY and amazon web services."
    result = extract_structured(text, _DICTIONARY, used_ocr=False)
    names = {s.canonical_name for s in result.skills}
    assert "Python" in names
    assert "AWS" in names


def test_skill_dictionary_avoids_substring_false_positives() -> None:
    # "C#" must not match inside "SQLC#Server" or similar noise; also verify
    # a bare word boundary check doesn't match "SQL" inside "NoSQLite".
    dictionary = SkillDictionary([("SQL", [])])
    result = extract_structured("We use NoSQLite for local caching.", dictionary, used_ocr=False)
    assert result.skills == []


def test_confidence_lower_when_ocr_used_and_no_matches() -> None:
    empty_dict = SkillDictionary([])
    # No name-like first line, no email/skills -> only the OCR penalty applies.
    text = "1234567890 garbled unreadable ocr noise"
    result = extract_structured(text, empty_dict, used_ocr=True)
    assert result.used_ocr is True
    assert result.parse_confidence < 0.3


def test_confidence_higher_with_email_name_and_skills() -> None:
    result = extract_structured(_RESUME_TEXT, _DICTIONARY, used_ocr=False)
    assert result.parse_confidence >= 0.8
