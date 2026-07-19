"""Structured extraction (§9 step 4-5, §8 "secondary: rule + dictionary").

M2 uses deterministic heuristics + dictionary matching only. §8 names
LLM-based extraction as the *primary* strategy, but that requires a real
Generation Engine provider (arrives §21/M5) — using the M0/M1 Mock provider
here would write placeholder text into candidate records, so it is
deliberately deferred. This module is the "secondary" validator/normalizer
described in §8, standing alone until the LLM stage is layered on top.
"""

from __future__ import annotations

import re

from app.ml.parser.base import MatchedSkill, StructuredResume

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}")
_YEARS_RE = re.compile(r"(\d{1,2})\+?\s*years?", re.IGNORECASE)
_EVIDENCE_RADIUS = 40


class SkillDictionary:
    """In-memory index of skill terms -> canonical name, for fast matching.

    Built once per worker task invocation from the `skills` table; matching
    itself does not touch the database.
    """

    def __init__(self, entries: list[tuple[str, list[str]]]) -> None:
        # Longest term first so multi-word skills match before substrings.
        self._terms: list[tuple[str, str]] = []
        for canonical_name, aliases in entries:
            for term in [canonical_name, *aliases]:
                self._terms.append((term, canonical_name))
        self._terms.sort(key=lambda t: len(t[0]), reverse=True)

    def match(self, text: str) -> list[MatchedSkill]:
        matches: dict[str, MatchedSkill] = {}
        for term, canonical_name in self._terms:
            if canonical_name in matches:
                continue
            pattern = re.compile(r"(?<![\w+#.])" + re.escape(term) + r"(?![\w+#])", re.IGNORECASE)
            m = pattern.search(text)
            if m:
                start = max(0, m.start() - _EVIDENCE_RADIUS)
                end = min(len(text), m.end() + _EVIDENCE_RADIUS)
                evidence = text[start:end].strip().replace("\n", " ")
                matches[canonical_name] = MatchedSkill(
                    canonical_name=canonical_name, evidence=evidence, source="extracted"
                )
        return list(matches.values())


def _guess_full_name(lines: list[str]) -> str:
    for line in lines[:5]:
        stripped = line.strip()
        if not stripped or "@" in stripped or any(ch.isdigit() for ch in stripped):
            continue
        words = stripped.split()
        if 1 <= len(words) <= 5 and all(w[:1].isalpha() for w in words):
            return stripped
    return ""


def guess_years_experience(text: str) -> int | None:
    """Best-effort "N years" extraction — reused for job requirements (M4)."""
    matches = [int(m.group(1)) for m in _YEARS_RE.finditer(text)]
    return max(matches) if matches else None


def extract_structured(
    text: str, skill_dictionary: SkillDictionary, *, used_ocr: bool
) -> StructuredResume:
    """Heuristic + dictionary extraction over raw resume text (§9 step 4-5)."""
    lines = [line for line in text.splitlines() if line.strip()]

    email_match = _EMAIL_RE.search(text)
    phone_match = _PHONE_RE.search(text)
    full_name = _guess_full_name(lines)
    years_experience = guess_years_experience(text)
    skills = skill_dictionary.match(text)
    summary = " ".join(lines[:3])[:500]

    confidence = 0.3
    if email_match:
        confidence += 0.2
    if full_name:
        confidence += 0.15
    if len(skills) >= 3:
        confidence += 0.2
    elif skills:
        confidence += 0.1
    if years_experience is not None:
        confidence += 0.05
    if used_ocr:
        confidence -= 0.15
    confidence = max(0.0, min(1.0, confidence))

    return StructuredResume(
        full_name=full_name,
        email=email_match.group(0) if email_match else "",
        phone=phone_match.group(0) if phone_match else "",
        years_experience=years_experience,
        summary=summary,
        skills=skills,
        parse_confidence=round(confidence, 2),
        used_ocr=used_ocr,
    )
