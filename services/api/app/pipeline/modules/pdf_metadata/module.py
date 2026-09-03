"""Pipeline adapter: FIT4701 metadata analyser → this project's ModuleResult.

The analyser still emits the original envelope (META.* finding codes, `data` keys,
Gemini score/confidence/summary). This wrapper maps that onto the pipeline
contract so the aggregator and UI keep working, while the extra envelope fields
travel with the dumped JSON.
"""

from __future__ import annotations

import asyncio
from typing import Any

from pydantic import Field

from app.pipeline.contracts import (
    AnalysisModule,
    DocumentContext,
    Finding,
    ModuleResult,
    ModuleStatus,
    Severity,
)

from .analyzer import DATA_KEYS, MODULE_VERSION, MetadataAnalyzer, _empty_data
from .scoring import resolve_api_key

# Human titles for the UI; codes and messages stay exactly as FIT4701 emitted them.
FINDING_TITLES: dict[str, str] = {
    "META.EDITOR_IN_PRODUCER": "Image editor in producer/creator",
    "META.MODIFIED_AFTER_ISSUE": "File modified after award date",
    "META.INCREMENTAL_UPDATES": "Incremental updates after issue",
    "META.FONT_MISMATCH": "Font subset mismatch",
    "META.NO_METADATA": "Stripped metadata or scan",
    "META.DATE_INCOHERENT": "Creation date after modification date",
    "META.FUTURE_TIMESTAMP": "Future timestamp",
    "META.XMP_INFO_MISMATCH": "Info dictionary disagrees with XMP",
    "META.OBJECT_STREAM_ANOMALY": "Object-stream or xref anomaly",
    "META.ANNOTATIONS_PRESENT": "Annotations present",
    "META.ENCRYPTED": "Encrypted PDF",
    "META.EXIFTOOL_UNAVAILABLE": "ExifTool unavailable",
}

_STATUS = {
    "ok": ModuleStatus.OK,
    "skipped": ModuleStatus.SKIPPED,
    "failed": ModuleStatus.ERROR,
    "timeout": ModuleStatus.TIMEOUT,
}

_SEVERITY = {
    "info": Severity.INFO,
    "low": Severity.LOW,
    "medium": Severity.MEDIUM,
    "high": Severity.HIGH,
    "critical": Severity.HIGH,
}


class MetadataFinding(Finding):
    """Finding plus the FIT4701 `message` field (same text as `detail`)."""

    message: str = ""


class PdfMetadataResult(ModuleResult):
    """ModuleResult plus the FIT4701 metadata envelope fields."""

    findings: list[MetadataFinding] = Field(default_factory=list)
    version: str = MODULE_VERSION
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    started_at: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)
    artifacts: list[Any] = Field(default_factory=list)
    summary: str | None = None


def _error_text(error: Any) -> str | None:
    if not error:
        return None
    if isinstance(error, dict):
        kind = error.get("type") or "Error"
        message = error.get("message") or ""
        return f"{kind}: {message}".strip()
    return str(error)


def envelope_to_result(envelope: dict[str, Any]) -> PdfMetadataResult:
    """Map a FIT4701 envelope onto the pipeline ModuleResult (plus extra JSON fields)."""
    confidence = envelope.get("confidence")
    findings: list[MetadataFinding] = []
    for item in envelope.get("findings") or []:
        code = str(item.get("code") or "")
        message = str(item.get("message") or "")
        findings.append(
            MetadataFinding(
                code=code,
                title=FINDING_TITLES.get(code, code),
                detail=message,
                severity=_SEVERITY.get(str(item.get("severity") or "info"), Severity.INFO),
                confidence=float(confidence) if confidence is not None else 1.0,
                evidence=dict(item.get("evidence") or {}),
                message=message,
            )
        )

    data = envelope.get("data") or {}
    return PdfMetadataResult(
        module="pdf_metadata",
        status=_STATUS.get(str(envelope.get("status")), ModuleStatus.ERROR),
        score=envelope.get("score"),
        findings=findings,
        duration_ms=int(envelope.get("duration_ms") or 0),
        error=_error_text(envelope.get("error")),
        version=str(envelope.get("version") or MODULE_VERSION),
        confidence=confidence,
        started_at=envelope.get("started_at"),
        data={key: data.get(key) for key in DATA_KEYS},
        artifacts=list(envelope.get("artifacts") or []),
        summary=envelope.get("summary"),
    )


class PdfMetadataModule(AnalysisModule):
    """PDF metadata & structure analysis — FIT4701 analyser, registered as pdf_metadata."""

    name = "pdf_metadata"

    def applies_to(self, ctx: DocumentContext) -> bool:
        # Any PDF, not just native ones. Metadata is readable on a scanned PDF
        # even though its object structure carries nothing - so run, and let
        # META.NO_METADATA cover image-only scans internally.
        return ctx.is_pdf

    async def run(self, ctx: DocumentContext) -> ModuleResult:
        try:
            envelope = await asyncio.to_thread(
                MetadataAnalyzer().run,
                ctx.path,
                api_key=resolve_api_key(),
                mime=ctx.content_type,
            )
        except Exception as exc:
            return PdfMetadataResult(
                module=self.name,
                status=ModuleStatus.ERROR,
                error=f"{type(exc).__name__}: {exc}",
                data=_empty_data(),
            )
        return envelope_to_result(envelope)
