"""Reference lists and fuzzy matching for institutions / diploma mills."""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
FUZZY_MATCH_THRESHOLD = 86
MILL_MATCH_THRESHOLD = 88


def _fuzzy_ratio(a: str, b: str) -> float:
    try:
        from rapidfuzz import fuzz

        # token_sort_ratio avoids "University of X" matching every "University of Y"
        # via shared tokens the way token_set_ratio can.
        return float(fuzz.token_sort_ratio(a, b))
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


def best_fuzzy_match(query: str, candidates: tuple[str, ...] | list[str]) -> tuple[str | None, float]:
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
