"""Mark vs grade consistency on transcript rows.

Australian universities map marks to grades with fixed bands (HD = 80-100,
D = 70-79, ...). A forger who raises a mark but not its grade, or upgrades a
grade (D -> HD) without touching the mark, leaves a row where the two disagree.
Rows are rebuilt from word positions so this works on both native text and OCR.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.pipeline.ocr_nlp.extract import WordSpan

# Common Australian bands (Monash, Swinburne, RMIT, UWA, ANU, ...).
STANDARD_BANDS: dict[str, tuple[int, int]] = {
    "HD": (80, 100),
    "D": (70, 79),
    "DI": (70, 79),
    "DN": (70, 79),
    "C": (60, 69),
    "CR": (60, 69),
    "P": (50, 59),
    "PA": (50, 59),
    "N": (0, 49),
    "NN": (0, 49),
}
# University of Melbourne's H-scale; its Pass band is wider than the standard one.
MELBOURNE_BANDS: dict[str, tuple[int, int]] = {
    "H1": (80, 100),
    "H2A": (75, 79),
    "H2B": (70, 74),
    "H3": (65, 69),
    "P": (50, 64),
    "N": (0, 49),
}

_MARK = re.compile(r"\d{2}|100")


@dataclass
class Mismatch:
    mark: int
    grade: str
    expected: str
    words: tuple[WordSpan, WordSpan]


def _rows(words: list[WordSpan]) -> list[list[WordSpan]]:
    """Group words into visual rows: same page, vertical centres within half a line height."""
    ordered = sorted(words, key=lambda w: (w.box.page, (w.box.y0 + w.box.y1) / 2))
    rows: list[list[WordSpan]] = []
    for word in ordered:
        centre = (word.box.y0 + word.box.y1) / 2
        height = max(1.0, word.box.y1 - word.box.y0)
        if rows:
            last = rows[-1]
            last_centre = sum((w.box.y0 + w.box.y1) / 2 for w in last) / len(last)
            if last[0].box.page == word.box.page and abs(centre - last_centre) <= height / 2:
                last.append(word)
                continue
        rows.append([word])
    return [sorted(row, key=lambda w: w.box.x0) for row in rows]


def _clean(token: str) -> str:
    return token.strip(".,;:()*").upper()


def _expected_grade(mark: int, bands: dict[str, tuple[int, int]]) -> str:
    return next((g for g, (lo, hi) in bands.items() if lo <= mark <= hi), "?")


def mark_grade_mismatches(words: list[WordSpan]) -> list[Mismatch]:
    tokens = {_clean(w.text) for w in words}
    bands = MELBOURNE_BANDS if tokens & {"H1", "H2A", "H2B", "H3"} else STANDARD_BANDS

    found: list[Mismatch] = []
    for row in _rows(words):
        for i, word in enumerate(row):
            grade = _clean(word.text)
            if grade not in bands:
                continue
            height = max(1.0, word.box.y1 - word.box.y0)
            # The mark sits in the column immediately before (most layouts) or after (UWA) the grade.
            for j in (i - 1, i + 1):
                if not 0 <= j < len(row) or not _MARK.fullmatch(_clean(row[j].text)):
                    continue
                gap = abs(row[j].box.x0 - word.box.x0)
                if gap > 12 * height:
                    continue
                mark = int(_clean(row[j].text))
                lo, hi = bands[grade]
                if not lo <= mark <= hi:
                    found.append(Mismatch(mark, grade, _expected_grade(mark, bands), (row[j], word)))
                break
    return found
