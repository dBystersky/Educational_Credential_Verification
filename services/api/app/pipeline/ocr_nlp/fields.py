"""Rule-based field extraction from credential text."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.pipeline.ocr_nlp.normalize import normalize_ocr_text
from app.pipeline.ocr_nlp.refdata import (
    find_diploma_mills_in_text,
    find_institutions_in_text,
)

_YEAR_TOKEN_RE = re.compile(r"\b([12][0-9O]{3})\b", re.IGNORECASE)

DEGREE_PATTERNS = [
    r"\b(?:Bachelor|B\.?Sc\.?|B\.?A\.?|B\.?Eng\.?|B\.?Tech\.?|B\.?Com\.?|B\.?Ed\.?)\b",
    r"\b(?:Master|M\.?Sc\.?|M\.?A\.?|M\.?Eng\.?|M\.?Tech\.?|M\.?Res\.?|MBA)\b",
    r"\b(?:Doctor|Ph\.?D\.?|D\.?Phil\.?|Ed\.?D\.?)\b",
    r"\b(?:Diploma|Advanced\s+Diploma|Certificate|Associate)\b",
    r"\b(?:Honours?|Honors?|Hons?)\b",
]

DATE_PATTERNS = [
    r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
    r"Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
    r"[a-z]*\.?\s+\d{1,2},?\s+(?:19|20)\d{2}\b",
    r"\b\d{1,2}[/\-.]\d{1,2}[/\-.](?:19|20)\d{2}\b",
    r"\b(?:19|20)\d{2}[/\-.]\d{1,2}[/\-.]\d{1,2}\b",
    r"\b(?:19|20)\d{2}\b",
]

INSTITUTION_PATTERNS = [
    r"(?m)\b(?:University|Universiteit|Universidad|Université)[ \t]+of[ \t]+[\w'’-]+(?:[ \t]+[\w'’-]+)*",
    r"(?m)\b(?:TAFE)[ \t]+[\w'’-]+(?:[ \t]+[\w'’-]+)*",
    r"(?m)\b[A-Z][\w'’-]+(?:[ \t]+[A-Z][\w'’-]+)*[ \t]+(?:University|College|Institute|TAFE)\b",
]

DURATION_PATTERN = re.compile(
    r"(?:from|enrolled|commenced|started)\s+(?:in\s+)?((?:19|20)\d{2}).{0,40}?"
    r"(?:to|until|graduat\w*|completed?|conferred|awarded).{0,20}?((?:19|20)\d{2})",
    re.IGNORECASE | re.DOTALL,
)

SAMPLE_MARKERS = ("example", "sample", "specimen", "not a real", "for demonstration")
PLACEHOLDER_MARKERS = (
    "lorem ipsum",
    "lorem",
    "ipsum",
    "placeholder",
    "your name here",
    "insert name",
)

# Phrases that look like institutions to naive regexes but are boilerplate.
_BOGUS_INSTITUTION = re.compile(
    r"\b(seal|affixed|hereto|council|token|whereof|authority|common seal|"
    r"admitted|examinations|requirements)\b",
    re.IGNORECASE,
)


@dataclass
class ExtractedFields:
    degrees: list[str] = field(default_factory=list)
    dates: list[str] = field(default_factory=list)
    institutions: list[str] = field(default_factory=list)
    matched_institutions: list[str] = field(default_factory=list)
    matched_mills: list[str] = field(default_factory=list)
    years: list[int] = field(default_factory=list)
    duration_years: list[tuple[int, int]] = field(default_factory=list)
    sample_markers: list[str] = field(default_factory=list)
    placeholder_markers: list[str] = field(default_factory=list)
    normalized_text: str = ""


def _normalize_ocr_digits(s: str) -> str:
    return re.sub(r"(?<=\d)[oO](?=\d)", "0", s)


def extract_years(text: str) -> list[int]:
    if not text:
        return []
    years: list[int] = []
    normalized = _normalize_ocr_digits(text)
    for m in _YEAR_TOKEN_RE.finditer(normalized):
        token = m.group(1).upper().replace("O", "0")
        try:
            y = int(token)
        except ValueError:
            continue
        if 1900 <= y <= 2199:
            years.append(y)
    return list(dict.fromkeys(years))


def _extract_with_regex(text: str, patterns: list[str]) -> list[str]:
    found: list[str] = []
    for pat in patterns:
        for m in re.finditer(pat, text, re.IGNORECASE):
            found.append(m.group(0).strip())
    return list(dict.fromkeys(found))


def _is_plausible_institution(phrase: str) -> bool:
    if len(phrase) < 6 or len(phrase) > 80:
        return False
    if _BOGUS_INSTITUTION.search(phrase):
        return False
    return True


def _degree_min_years(degree_text: str) -> float:
    lower = degree_text.lower()
    if any(k in lower for k in ("phd", "doctor", "d.phil", "ed.d")):
        return 3.0
    if any(k in lower for k in ("master", "m.sc", "m.a", "mba", "m.eng")):
        return 1.0
    if "bachelor" in lower or re.search(r"\bb\.?\s?(sc|a|eng|tech|com|ed)\b", lower):
        return 3.0
    if "advanced diploma" in lower:
        return 1.5
    if "diploma" in lower:
        return 1.0
    if "certificate" in lower:
        return 0.25
    return 1.0


def extract_fields(text: str) -> ExtractedFields:
    cleaned = normalize_ocr_text(text)
    degrees = _extract_with_regex(cleaned, DEGREE_PATTERNS)
    dates = _extract_with_regex(cleaned, DATE_PATTERNS)
    raw_institutions = _extract_with_regex(cleaned, INSTITUTION_PATTERNS)
    institutions = [i for i in raw_institutions if _is_plausible_institution(i)]
    years = extract_years(cleaned)

    # Authoritative matches against curated lists (handles letter-spaced headers).
    matched_institutions = [name for name, _ in find_institutions_in_text(cleaned)]
    matched_mills = [name for name, _ in find_diploma_mills_in_text(cleaned)]

    # Prefer known matches in the institutions list shown to rules/UI.
    for name in matched_institutions:
        if name not in institutions:
            institutions.insert(0, name)

    durations: list[tuple[int, int]] = []
    for m in DURATION_PATTERN.finditer(cleaned):
        try:
            start, end = int(m.group(1)), int(m.group(2))
        except ValueError:
            continue
        durations.append((start, end))

    lower = cleaned.lower()
    markers = [m for m in SAMPLE_MARKERS if m in lower]
    placeholders = [m for m in PLACEHOLDER_MARKERS if m in lower]

    return ExtractedFields(
        degrees=degrees,
        dates=dates,
        institutions=institutions,
        matched_institutions=matched_institutions,
        matched_mills=matched_mills,
        years=years,
        duration_years=durations,
        sample_markers=markers,
        placeholder_markers=placeholders,
        normalized_text=cleaned,
    )


def current_utc_year() -> int:
    return datetime.now(UTC).year


def min_expected_duration_years(degrees: list[str]) -> float:
    if not degrees:
        return 1.0
    return max(_degree_min_years(d) for d in degrees)
