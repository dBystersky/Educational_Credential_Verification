"""Rule checks that turn extracted fields into Findings."""

from __future__ import annotations

from app.pipeline.contracts import BoundingBox, Finding, Severity
from app.pipeline.ocr_nlp.extract import WordSpan, regions_for_phrase
from app.pipeline.ocr_nlp.fields import (
    ExtractedFields,
    current_utc_year,
    min_expected_duration_years,
)
from app.pipeline.ocr_nlp.refdata import (
    FUZZY_MATCH_THRESHOLD,
    MILL_MATCH_THRESHOLD,
    match_diploma_mill,
    match_institution,
)


def _finding(
    code: str,
    title: str,
    detail: str,
    severity: Severity,
    confidence: float,
    regions: list[BoundingBox] | None = None,
    evidence: dict | None = None,
) -> Finding:
    return Finding(
        code=code,
        title=title,
        detail=detail,
        severity=severity,
        confidence=confidence,
        regions=regions or [],
        evidence=evidence or {},
    )


def run_rules(fields: ExtractedFields, words: list[WordSpan]) -> list[Finding]:
    findings: list[Finding] = []

    if not fields.degrees:
        findings.append(
            _finding(
                "NLP_MISSING_DEGREE",
                "No degree wording found",
                "Expected phrases such as Bachelor, Master, PhD, Diploma, or Certificate.",
                Severity.LOW,
                0.55,
            )
        )

    if not fields.dates and not fields.years:
        findings.append(
            _finding(
                "NLP_MISSING_DATE",
                "No date or year found",
                "Credentials typically include a graduation or issue date.",
                Severity.LOW,
                0.5,
            )
        )

    if not fields.institutions:
        findings.append(
            _finding(
                "NLP_MISSING_INSTITUTION",
                "No institution name found",
                "Expected phrases such as 'University of …' or '… College'.",
                Severity.LOW,
                0.55,
            )
        )

    for marker in fields.sample_markers:
        regions = regions_for_phrase(words, marker)
        findings.append(
            _finding(
                "NLP_SAMPLE_WATERMARK",
                "Sample or example wording detected",
                f"The phrase '{marker}' appears in the document text, which often "
                "indicates a template rather than an issued credential.",
                Severity.HIGH,
                0.85,
                regions=regions,
                evidence={"marker": marker},
            )
        )
        break  # one watermark finding is enough

    year_now = current_utc_year()
    if fields.years:
        max_year = max(fields.years)
        if max_year > year_now + 1:
            # Prefer regions for the year token
            regions = regions_for_phrase(words, str(max_year))
            findings.append(
                _finding(
                    "NLP_FUTURE_YEAR",
                    "Document contains a future year",
                    f"Found year {max_year}. Issued or graduation dates far in the "
                    "future are unusual for real credentials.",
                    Severity.MEDIUM,
                    0.8,
                    regions=regions,
                    evidence={"years": fields.years, "max_year": max_year},
                )
            )

    # Conflicting years far apart without an explicit multi-year program narrative
    if len(fields.years) >= 2:
        span = max(fields.years) - min(fields.years)
        if span > 10 and not fields.duration_years:
            findings.append(
                _finding(
                    "NLP_DATE_INCONSISTENT",
                    "Inconsistent years on the document",
                    f"Years on the document span {span} years "
                    f"({min(fields.years)}–{max(fields.years)}) without a clear "
                    "enrolment-to-graduation duration, which may indicate mixed or "
                    "altered fields.",
                    Severity.MEDIUM,
                    0.65,
                    evidence={"years": fields.years, "span": span},
                )
            )

    # Duration checks
    min_years = min_expected_duration_years(fields.degrees)
    for start, end in fields.duration_years:
        if end < start:
            findings.append(
                _finding(
                    "NLP_DATE_INCONSISTENT",
                    "Graduation before enrolment",
                    f"End year {end} is earlier than start year {start}.",
                    Severity.HIGH,
                    0.9,
                    evidence={"start": start, "end": end},
                )
            )
            continue
        length = end - start
        # Allow same-year certificates; flag only clearly short bachelor/master/phd
        if length < min_years and min_years >= 1.0 and length < 1:
            findings.append(
                _finding(
                    "NLP_DURATION_IMPLAUSIBLE",
                    "Implausibly short degree duration",
                    f"Inferred duration of {length} year(s) is shorter than expected "
                    f"(~{min_years:g} years) for the detected degree type.",
                    Severity.HIGH,
                    0.75,
                    evidence={
                        "start": start,
                        "end": end,
                        "length": length,
                        "expected_min": min_years,
                        "degrees": fields.degrees,
                    },
                )
            )
        elif length + 0.01 < min_years and min_years >= 3.0 and length <= 1:
            findings.append(
                _finding(
                    "NLP_DURATION_IMPLAUSIBLE",
                    "Implausibly short degree duration",
                    f"Inferred duration of {length} year(s) is shorter than expected "
                    f"(~{min_years:g} years) for a bachelor/doctoral-level award.",
                    Severity.HIGH,
                    0.8,
                    evidence={
                        "start": start,
                        "end": end,
                        "length": length,
                        "expected_min": min_years,
                        "degrees": fields.degrees,
                    },
                )
            )

    # Institution / mill matching
    matched_any = False
    best_inst_score = 0.0
    best_inst_name: str | None = None
    best_query: str | None = None

    for inst in fields.institutions:
        mill_name, mill_score = match_diploma_mill(inst)
        if mill_name and mill_score >= MILL_MATCH_THRESHOLD:
            findings.append(
                _finding(
                    "NLP_DIPLOMA_MILL",
                    "Institution matches a known diploma mill",
                    f"'{inst}' closely matches known diploma-mill name "
                    f"'{mill_name}' (similarity {mill_score:.0f}%).",
                    Severity.HIGH,
                    min(0.99, mill_score / 100.0),
                    regions=regions_for_phrase(words, inst),
                    evidence={
                        "query": inst,
                        "matched": mill_name,
                        "score": mill_score,
                    },
                )
            )
            continue

        ref_name, ref_score = match_institution(inst)
        if ref_score > best_inst_score:
            best_inst_score = ref_score
            best_inst_name = ref_name
            best_query = inst
        if ref_name and ref_score >= FUZZY_MATCH_THRESHOLD:
            matched_any = True

    if (
        fields.institutions
        and not matched_any
        and not any(f.code == "NLP_DIPLOMA_MILL" for f in findings)
    ):
        findings.append(
            _finding(
                "NLP_INSTITUTION_UNMATCHED",
                "Institution not found in Australian reference list",
                (
                    f"Extracted institution '{best_query}' did not closely match "
                    f"known Australian providers"
                    + (
                        f" (closest: '{best_inst_name}' at {best_inst_score:.0f}%)"
                        if best_inst_name
                        else ""
                    )
                    + ". This is a soft signal — overseas issuers may be legitimate."
                ),
                Severity.LOW,
                0.45,
                regions=regions_for_phrase(words, best_query or ""),
                evidence={
                    "query": best_query,
                    "closest": best_inst_name,
                    "score": best_inst_score,
                    "institutions": fields.institutions,
                },
            )
        )

    if fields.degrees and (fields.dates or fields.years) and fields.institutions:
        soft_only = not any(
            f.severity in (Severity.HIGH, Severity.MEDIUM)
            or f.code
            in {
                "NLP_INSTITUTION_UNMATCHED",
                "NLP_MISSING_DEGREE",
                "NLP_MISSING_DATE",
                "NLP_MISSING_INSTITUTION",
            }
            for f in findings
        )
        if soft_only:
            findings.append(
                _finding(
                    "NLP_CONTENT_LOOKS_COMPLETE",
                    "Credential-like content present",
                    "Document text contains degree, date, and institution wording "
                    "without strong NLP fraud indicators.",
                    Severity.INFO,
                    0.7,
                    evidence={
                        "degrees": fields.degrees,
                        "dates": fields.dates,
                        "institutions": fields.institutions,
                    },
                )
            )

    return findings
