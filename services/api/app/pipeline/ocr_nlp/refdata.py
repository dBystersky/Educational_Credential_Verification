"""Reference lists and fuzzy matching for institutions / diploma mills."""

from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from pathlib import Path

from app.pipeline.ocr_nlp.normalize import letters_only, normalize_ocr_text

logger = logging.getLogger(__name__)

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
FUZZY_MATCH_THRESHOLD = 86
MILL_MATCH_THRESHOLD = 88
# Lower bar when scanning the whole page (OCR noise is expected).
TEXT_SCAN_THRESHOLD = 82


def _fuzzy_ratio(a: str, b: str) -> float:
    try:
        from rapidfuzz import fuzz

        # token_sort_ratio avoids "University of X" matching every "University of Y"
        # via shared tokens the way token_set_ratio can.
        return float(fuzz.token_sort_ratio(a, b))
    except ImportError:
        from difflib import SequenceMatcher

        return SequenceMatcher(None, a.lower(), b.lower()).ratio() * 100.0


def _partial_ratio(a: str, b: str) -> float:
    try:
        from rapidfuzz import fuzz

        return float(fuzz.partial_ratio(a, b))
    except ImportError:
        from difflib import SequenceMatcher

        return SequenceMatcher(None, a.lower(), b.lower()).ratio() * 100.0


@lru_cache(maxsize=1)
def load_institutions() -> tuple[str, ...]:
    path = _DATA_DIR / "australian_institutions.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return tuple(str(x) for x in data)
    except Exception:
        logger.exception("failed to load australian_institutions.json")
        return ()


@lru_cache(maxsize=1)
def load_diploma_mills() -> tuple[str, ...]:
    path = _DATA_DIR / "diploma_mills.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return tuple(str(x) for x in data)
    except Exception:
        logger.exception("failed to load diploma_mills.json")
        return ()


def best_fuzzy_match(
    query: str, candidates: tuple[str, ...] | list[str]
) -> tuple[str | None, float]:
    if not query or not candidates:
        return None, 0.0
    best_name: str | None = None
    best_score = 0.0
    for name in candidates:
        score = _fuzzy_ratio(query, name)
        if score > best_score:
            best_score = score
            best_name = name
    return best_name, best_score


def match_institution(name: str) -> tuple[str | None, float]:
    return best_fuzzy_match(name, load_institutions())


def match_diploma_mill(name: str) -> tuple[str | None, float]:
    return best_fuzzy_match(name, load_diploma_mills())


def _distinctive_token(name: str) -> str | None:
    """Return a distinctive word from an institution name (e.g. Monash)."""
    stop = {
        "UNIVERSITY",
        "OF",
        "THE",
        "AND",
        "INSTITUTE",
        "COLLEGE",
        "AUSTRALIA",
        "TECHNOLOGY",
        "TAFE",
        "NATIONAL",
    }
    for token in re.findall(r"[A-Za-z]+", name.upper()):
        if token not in stop and len(token) >= 4:
            return token
    return None


def find_institutions_in_text(text: str) -> list[tuple[str, float]]:
    """Scan full-page text for known Australian institutions.

    Handles letter-spaced OCR headers like 'M O N A S H U N I V E R S I T Y'
    by searching a letters-only compact form as well as the cleaned string.
    """
    if not text:
        return []

    cleaned = normalize_ocr_text(text)
    compact = letters_only(cleaned)
    # Also include raw letters-only in case collapse missed junk glyphs.
    compact_raw = letters_only(text)
    haystacks = [cleaned.upper(), compact, compact_raw]

    found: list[tuple[str, float]] = []
    for inst in load_institutions():
        needle = letters_only(inst)
        score = 0.0
        if needle and any(needle in h for h in (compact, compact_raw)):
            score = 98.0
        else:
            token = _distinctive_token(inst)
            # Distinctive token alone (MONASH) inside compact OCR letters.
            if token and any(token in h for h in (compact, compact_raw)):
                # Prefer also seeing UNIVERSITY nearby when the official name has it.
                if "UNIVERSITY" in needle:
                    if any("UNIVERSITY" in h for h in haystacks) or any(
                        "UNIV" in h for h in (compact, compact_raw)
                    ):
                        score = 94.0
                else:
                    score = 90.0
            if score < TEXT_SCAN_THRESHOLD:
                # Fuzzy partial against cleaned text / compact form
                partial = max(
                    _partial_ratio(inst.upper(), cleaned.upper()),
                    _partial_ratio(needle, compact) if needle else 0.0,
                )
                score = max(score, partial)

        if score >= TEXT_SCAN_THRESHOLD:
            found.append((inst, score))

    found.sort(key=lambda x: x[1], reverse=True)
    # Deduplicate keeping best score
    seen: set[str] = set()
    unique: list[tuple[str, float]] = []
    for name, score in found:
        if name not in seen:
            seen.add(name)
            unique.append((name, score))
    return unique


def find_diploma_mills_in_text(text: str) -> list[tuple[str, float]]:
    if not text:
        return []
    cleaned = normalize_ocr_text(text)
    compact = letters_only(cleaned)
    found: list[tuple[str, float]] = []
    for mill in load_diploma_mills():
        needle = letters_only(mill)
        score = 0.0
        if needle and needle in compact:
            score = 98.0
        else:
            score = max(
                _partial_ratio(mill.upper(), cleaned.upper()),
                _partial_ratio(needle, compact) if needle else 0.0,
            )
        if score >= MILL_MATCH_THRESHOLD:
            found.append((mill, score))
    found.sort(key=lambda x: x[1], reverse=True)
    return found
