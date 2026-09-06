"""Orchestrate extraction → fields → rules → score for one document."""

from __future__ import annotations

from dataclasses import dataclass

from app.pipeline.contracts import (
    DocumentContext,
    Finding,
    ModuleResult,
    ModuleStatus,
    Severity,
)
from app.pipeline.ocr_nlp.extract import ExtractedText, extract_text
from app.pipeline.ocr_nlp.fields import extract_fields
from app.pipeline.ocr_nlp.rules import run_rules
from app.pipeline.ocr_nlp.score import authenticity_score


@dataclass
class AnalysisOutcome:
    result: ModuleResult
    extracted_text: ExtractedText | None = None


def analyse_document_text(ctx: DocumentContext) -> AnalysisOutcome:
    extracted = extract_text(ctx)

    if not extracted.text.strip():
        reason = extracted.error or "no extractable text"
        # Unassessable: do not return 0.0 authenticity.
        return AnalysisOutcome(
            result=ModuleResult(
                module="ocr_nlp",
                status=ModuleStatus.SKIPPED,
                score=None,
                findings=[],
                error=reason,
            ),
            extracted_text=extracted,
        )

    fields = extract_fields(extracted.text)
    findings: list[Finding] = run_rules(fields, extracted.words)

    if extracted.source == "ocr":
        findings.insert(
            0,
            Finding(
                code="NLP_OCR_USED",
                title="Text obtained via OCR",
                detail=(
                    "The document had little or no native text layer; "
                    "Tesseract OCR was used to read visible text."
                ),
                severity=Severity.INFO,
                confidence=0.6,
                evidence={"source": "ocr", "pages": extracted.pages_processed},
            ),
        )

    score = authenticity_score(findings)
    return AnalysisOutcome(
        result=ModuleResult(
            module="ocr_nlp",
            status=ModuleStatus.OK,
            score=score,
            findings=findings,
        ),
        extracted_text=extracted,
    )
