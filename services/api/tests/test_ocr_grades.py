"""Mark vs grade consistency rule (NLP_MARK_GRADE_MISMATCH)."""

from __future__ import annotations

from app.pipeline.contracts import BoundingBox
from app.pipeline.ocr_nlp.extract import WordSpan
from app.pipeline.ocr_nlp.fields import extract_fields
from app.pipeline.ocr_nlp.grades import mark_grade_mismatches
from app.pipeline.ocr_nlp.rules import run_rules
from app.pipeline.ocr_nlp.score import authenticity_score


def _row(y: float, *tokens: str, page: int = 0) -> list[WordSpan]:
    """Lay tokens out left-to-right on one line, 60pt apart, 10pt tall."""
    return [
        WordSpan(text=t, box=BoundingBox(page=page, x0=40 + 60 * i, y0=y, x1=40 + 60 * i + 30, y1=y + 10))
        for i, t in enumerate(tokens)
    ]


def test_consistent_rows_raise_nothing():
    words = _row(100, "ENG1005", "MATHS", "6", "86", "HD") + _row(120, "FIT2004", "ALGOS", "6", "73", "D")
    assert mark_grade_mismatches(words) == []


def test_raised_mark_without_grade_change_is_caught():
    mismatches = mark_grade_mismatches(_row(100, "FIT3155", "ADV", "6", "85", "C"))
    assert [(m.mark, m.grade, m.expected) for m in mismatches] == [(85, "C", "HD")]


def test_upgraded_grade_without_mark_change_is_caught():
    mismatches = mark_grade_mismatches(_row(100, "FIT1056", "WEB", "6", "73", "HD"))
    assert [(m.mark, m.grade) for m in mismatches] == [(73, "HD")]


def test_grade_before_mark_layout_is_read():
    # UWA prints the grade column before the mark column.
    assert mark_grade_mismatches(_row(100, "ENSC3003", "FLUIDS", "1", "6", "D", "72")) == []
    assert len(mark_grade_mismatches(_row(100, "ENSC3003", "FLUIDS", "1", "6", "HD", "72"))) == 1


def test_melbourne_scale_uses_its_own_bands():
    words = _row(100, "MAST10006", "CALC", "H1", "85") + _row(120, "COMP10001", "PROG", "P", "62")
    assert mark_grade_mismatches(words) == []


def test_rows_on_different_lines_are_not_paired():
    words = _row(100, "HD") + _row(140, "55")
    assert mark_grade_mismatches(words) == []


def test_rule_lowers_the_ocr_score():
    words = _row(100, "FIT1056", "WEB", "6", "73", "HD")
    fields = extract_fields("Monash University Bachelor of Engineering 2024")
    findings = run_rules(fields, words)
    assert any(f.code == "NLP_MARK_GRADE_MISMATCH" for f in findings)
    clean = run_rules(fields, _row(100, "FIT1056", "WEB", "6", "83", "HD"))
    assert authenticity_score(findings) < authenticity_score(clean)
