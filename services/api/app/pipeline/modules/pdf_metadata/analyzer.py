"""Metadata analyser: extract → rule-check → Gemini score → ModuleResult envelope.

This is the synchronous core. ``PdfMetadataModule`` calls ``run()`` on a worker
thread. Status meaning:

  ok       extraction + scoring succeeded (a low score is still ok — that is
           suspicion, not a module crash)
  skipped  not a PDF
  failed   missing Gemini key, missing file, or an unexpected exception
"""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar

from .dates import parse_award_date, utc_now_iso
from .extract import extract_all
from .rules import evaluate_findings
from .scoring import MissingApiKeyError, gemini_score, resolve_api_key

MODULE_VERSION = "1.0.0"

# Exact keys required by the architecture's metadata data payload.
# ``extract_all`` may return more internally; only these are stored on `data`.
DATA_KEYS = (
    "producer",
    "creator",
    "created_at",
    "modified_at",
    "pdf_version",
    "page_count",
    "encrypted",
    "has_xmp",
    "incremental_updates",
    "embedded_fonts",
    "font_subset_mismatch",
    "annotation_count",
    "object_stream_anomalies",
    "tool_class",
)


def _empty_data() -> dict[str, Any]:
    """Return a blank metadata data object for failed/skipped results.

    Same keys as a successful `data` object so consumers can always index them.
    """
    return {
        "producer": None,
        "creator": None,
        "created_at": None,
        "modified_at": None,
        "pdf_version": None,
        "page_count": 0,
        "encrypted": False,
        "has_xmp": False,
        "incremental_updates": 0,
        "embedded_fonts": [],
        "font_subset_mismatch": False,
        "annotation_count": 0,
        "object_stream_anomalies": [],
        "tool_class": "unknown",
    }


def _envelope(
    *,
    status: str,
    score: float | None,
    confidence: float | None,
    started_at: str,
    duration_ms: int,
    findings: list[dict[str, Any]],
    data: dict[str, Any],
    error: dict[str, str] | None,
    summary: str | None = None,
) -> dict[str, Any]:
    """Assemble the shared ModuleResult JSON envelope for this module.

    `module` stays `"metadata"` here (original analyser name). The pipeline
    adapter rewrites it to `"pdf_metadata"` before the result is stored.
    """
    return {
        "module": "metadata",
        "version": MODULE_VERSION,
        "status": status,
        "score": score,
        "confidence": confidence,
        "started_at": started_at,
        "duration_ms": duration_ms,
        "findings": findings,
        "data": data,
        "artifacts": [],
        "error": error,
        "summary": summary,
    }


class MetadataAnalyzer:
    """PDF metadata analyser that implements the project's Analyzer protocol shape."""

    name: ClassVar[str] = "metadata"
    version: ClassVar[str] = MODULE_VERSION

    def supports(self, path: Path, mime: str | None = None) -> bool:
        """Return True when the input looks like a PDF by MIME or file extension."""
        if mime and mime.lower() in {"application/pdf", "application/x-pdf"}:
            return True
        return path.suffix.lower() == ".pdf"

    def run(
        self,
        path: Path | str,
        *,
        award_date: str | datetime | None = None,
        api_key: str | None = None,
        model: str | None = None,
        exiftool_path: str | None = None,
        mime: str | None = None,
    ) -> dict[str, Any]:
        """Run the full metadata pipeline and return a ModuleResult dict.

        `award_date` is optional. When omitted, rules try to read an issue date
        from page text. `api_key` may also come from the environment.
        """
        started_at = utc_now_iso()
        t0 = time.perf_counter()
        pdf_path = Path(path)

        # Fail fast when no Gemini key is configured — do not extract or score
        # with a heuristic. A missing key is a module failure, not "forged".
        if not resolve_api_key(api_key):
            return _envelope(
                status="failed",
                score=None,
                confidence=None,
                started_at=started_at,
                duration_ms=int((time.perf_counter() - t0) * 1000),
                findings=[],
                data=_empty_data(),
                error={
                    "type": "MissingApiKeyError",
                    "message": (
                        "A Gemini API key is required. Pass --api-key or set "
                        "GEMINI_API_KEY / GOOGLE_API_KEY."
                    ),
                },
            )

        if not pdf_path.exists():
            return _envelope(
                status="failed",
                score=None,
                confidence=None,
                started_at=started_at,
                duration_ms=int((time.perf_counter() - t0) * 1000),
                findings=[],
                data=_empty_data(),
                error={"type": "FileNotFoundError", "message": f"PDF not found: {pdf_path}"},
            )

        if not self.supports(pdf_path, mime=mime):
            return _envelope(
                status="skipped",
                score=None,
                confidence=None,
                started_at=started_at,
                duration_ms=int((time.perf_counter() - t0) * 1000),
                findings=[],
                data=_empty_data(),
                error={
                    "type": "UnsupportedType",
                    "message": "Metadata analyser supports PDF files only.",
                },
            )

        try:
            extracted = extract_all(pdf_path, exiftool_path=exiftool_path)
            # Pin to DATA_KEYS so extra extract internals never leak into `data`.
            data = {key: extracted["data"].get(key) for key in DATA_KEYS}
            extras = extracted["extras"]  # page text, font evidence, info vs XMP
            parsed_award = (
                award_date
                if isinstance(award_date, datetime)
                else parse_award_date(award_date)
            )
            findings = evaluate_findings(data, extras, award_date=parsed_award)
            scored = gemini_score(data, findings, api_key=api_key, model=model)
            return _envelope(
                status="ok",
                score=scored["score"],
                confidence=scored["confidence"],
                started_at=started_at,
                duration_ms=int((time.perf_counter() - t0) * 1000),
                findings=findings,
                data=data,
                error=None,
                summary=scored.get("summary"),
            )
        except MissingApiKeyError as exc:
            # gemini_score also requires a key; keep the same failed shape.
            return _envelope(
                status="failed",
                score=None,
                confidence=None,
                started_at=started_at,
                duration_ms=int((time.perf_counter() - t0) * 1000),
                findings=[],
                data=_empty_data(),
                error={"type": "MissingApiKeyError", "message": str(exc)},
            )
        except Exception as exc:
            # Suspicion is a low score; an exception means the module itself broke.
            return _envelope(
                status="failed",
                score=None,
                confidence=None,
                started_at=started_at,
                duration_ms=int((time.perf_counter() - t0) * 1000),
                findings=[],
                data=_empty_data(),
                error={"type": type(exc).__name__, "message": str(exc)},
            )
