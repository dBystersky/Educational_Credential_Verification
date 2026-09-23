"""Pipeline adapter: FIT4701 metadata analyser → this project's ModuleResult.

The analyser still emits the original envelope (META.* finding codes, `data` keys,
Gemini score/confidence/summary). This wrapper maps that onto the pipeline
contract so the aggregator and UI keep working, while the extra envelope fields
travel with the dumped JSON.

Two JSON shapes exist on purpose:
  * Internal envelope (`module: "metadata"`, `status: failed`, findings with
    `message`) — kept so scoring/tests match the original analyser.
  * Pipeline result (`module: "pdf_metadata"`, `status: error`, findings with
    `title`/`detail` plus `message`) — what Mongo and the front-end store.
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
    "META.MODIFIED_AFTER_ISSUE": "File modified after issue",
    "META.POSSIBLE_ISSUER_MODIFICATION": "Later save may be from issuer",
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

# FIT4701 used "failed"; this pipeline's ModuleStatus has "error" instead.
_STATUS = {
    "ok": ModuleStatus.OK,
    "skipped": ModuleStatus.SKIPPED,
    "failed": ModuleStatus.ERROR,
    "timeout": ModuleStatus.TIMEOUT,
}

# This project's Severity enum has no "critical"; treat it as high.
_SEVERITY = {
    "info": Severity.INFO,
    "low": Severity.LOW,
    "medium": Severity.MEDIUM,
    "high": Severity.HIGH,
    "critical": Severity.HIGH,
}


class MetadataFinding(Finding):
    """Finding plus the FIT4701 `message` field (same text as `detail`).

    `detail` is what the UI renders; `message` is preserved so dumped JSON still
    has the original tag. Override `findings` on ``PdfMetadataResult`` to this
    type so `model_dump()` does not strip `message`.
    """

    message: str = ""


class PdfMetadataResult(ModuleResult):
    """ModuleResult plus the FIT4701 metadata envelope fields.

    Extra fields (`data`, `summary`, `confidence`, …) ride along in Mongo. The
    aggregator only reads `module` / `status` / `score`, so they are safe.
    """

    findings: list[MetadataFinding] = Field(default_factory=list)
    version: str = MODULE_VERSION
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    started_at: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)
    artifacts: list[Any] = Field(default_factory=list)
    summary: str | None = None  # Gemini 1–2 sentence rationale shown under the score


def _error_text(error: Any) -> str | None:
    """Flatten `{type, message}` from the envelope into the pipeline's string error."""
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
                detail=message,  # UI copy; same string as FIT4701 `message`
                severity=_SEVERITY.get(str(item.get("severity") or "info"), Severity.INFO),
                # Per-finding confidence is not produced by the analyser; reuse
                # the module-level Gemini confidence so the contract is filled.
                confidence=float(confidence) if confidence is not None else 1.0,
                evidence=dict(item.get("evidence") or {}),
                message=message,
            )
        )

    data = envelope.get("data") or {}
    return PdfMetadataResult(
        module="pdf_metadata",  # registry / weights key; not the internal "metadata"
        status=_STATUS.get(str(envelope.get("status")), ModuleStatus.ERROR),
        score=envelope.get("score"),
        findings=findings,
        duration_ms=int(envelope.get("duration_ms") or 0),
        error=_error_text(envelope.get("error")),
        version=str(envelope.get("version") or MODULE_VERSION),
        confidence=confidence,
        started_at=envelope.get("started_at"),
        data={key: data.get(key) for key in DATA_KEYS},  # exact payload keys only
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
        # Extraction + Gemini HTTP are blocking. Run them in a worker thread so
        # other modules on the event loop are not frozen for the whole timeout.
        try:
            envelope = await asyncio.to_thread(
                MetadataAnalyzer().run,
                ctx.path,
                api_key=resolve_api_key(),  # GEMINI_API_KEY / GOOGLE_API_KEY
                mime=ctx.content_type,
            )
        except Exception as exc:
            # Analyser already catches most failures into an envelope; this is
            # the last line of defence so a bug here cannot sink the pipeline.
            return PdfMetadataResult(
                module=self.name,
                status=ModuleStatus.ERROR,
                error=f"{type(exc).__name__}: {exc}",
                data=_empty_data(),
            )
        return envelope_to_result(envelope)
