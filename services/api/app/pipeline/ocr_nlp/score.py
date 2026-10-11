"""Map NLP findings to an authenticity score in [0, 1]."""

from __future__ import annotations

from app.pipeline.contracts import Finding, Severity

# Authenticity starts at 1.0; evidence of problems lowers the score.
_PENALTIES: dict[str, float] = {
    "NLP_DIPLOMA_MILL": 0.55,
    "NLP_SAMPLE_WATERMARK": 0.40,
    "NLP_PLACEHOLDER_TEXT": 0.40,
    "NLP_DURATION_IMPLAUSIBLE": 0.35,
    "NLP_MARK_GRADE_MISMATCH": 0.35,
    "NLP_FUTURE_YEAR": 0.25,
    "NLP_DATE_INCONSISTENT": 0.20,
    "NLP_INSTITUTION_UNMATCHED": 0.08,
    "NLP_MISSING_DEGREE": 0.10,
    "NLP_MISSING_DATE": 0.08,
    "NLP_MISSING_INSTITUTION": 0.10,
}

_SEVERITY_FLOOR: dict[Severity, float] = {
    Severity.HIGH: 0.15,
    Severity.MEDIUM: 0.08,
    Severity.LOW: 0.04,
    Severity.INFO: 0.0,
}


def authenticity_score(findings: list[Finding]) -> float:
    score = 1.0
    skip_codes = {
        "NLP_CONTENT_LOOKS_COMPLETE",
        "NLP_INSTITUTION_MATCHED",
        "NLP_OCR_USED",
    }
    for finding in findings:
        if finding.code in skip_codes:
            continue
        penalty = _PENALTIES.get(finding.code)
        if penalty is None:
            penalty = _SEVERITY_FLOOR.get(finding.severity, 0.05)
        # Scale slightly by finding confidence
        score -= penalty * (0.7 + 0.3 * finding.confidence)
    return round(max(0.0, min(1.0, score)), 4)
