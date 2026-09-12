"""Map extracted PDF metadata onto ModuleResult findings.

Each rule is independent: a PDF can raise several META.* codes. Severity is a
hint for Gemini and the UI, not a weight applied here — this module never
aggregates its own score. Info findings (stripped metadata, missing ExifTool)
are meant to lower confidence only.
"""

# ruff: noqa: UP017

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .dates import parse_datetime, to_iso_z
from .tool_class import consumer_resave_evidence, editor_evidence

# Higher rank sorts first when findings are returned to the caller.
SEVERITY_RANK = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}


def _finding(code: str, severity: str, message: str, evidence: dict[str, Any]) -> dict[str, Any]:
    """Build one finding object in the shared ModuleResult shape."""
    return {
        "code": code,
        "severity": severity,
        "message": message,
        "evidence": evidence,
    }


def evaluate_findings(
    data: dict[str, Any],
    extras: dict[str, Any],
) -> list[dict[str, Any]]:
    """Apply the metadata rule table and return severity-sorted findings."""
    findings: list[dict[str, Any]] = []
    producer = data.get("producer")
    creator = data.get("creator")
    created_at = parse_datetime(data.get("created_at"))
    modified_at = parse_datetime(data.get("modified_at"))

    # High: image editor named in producer/creator — typical of a screenshot
    # or raster export being "printed" to PDF rather than an issuer pipeline.
    editor = editor_evidence(producer, creator)
    if editor or data.get("tool_class") == "image_editor":
        findings.append(
            _finding(
                "META.EDITOR_IN_PRODUCER",
                "high",
                "Producer or creator names an image editor rather than a document pipeline.",
                {
                    "producer": producer,
                    "creator": creator,
                    "tool_class": data.get("tool_class"),
                    "match": editor,
                },
            )
        )

    # ModDate after CreationDate. Split by tool trail so portal re-saves do
    # not look like tampering. Info does not lower the authenticity score.
    if created_at and modified_at and modified_at.date() > created_at.date():
        dates = {
            "modified_at": to_iso_z(modified_at),
            "created_at": to_iso_z(created_at),
        }
        resave = consumer_resave_evidence(producer, creator)
        if resave:
            # Preview / Photoshop / Canva / Chrome / Quartz print-to-PDF.
            findings.append(
                _finding(
                    "META.MODIFIED_AFTER_ISSUE",
                    "high",
                    (
                        f"Modification timestamp {dates['modified_at']} postdates the issue "
                        f"timestamp {dates['created_at']} (PDF CreationDate)."
                    ),
                    {**dates, "resave": resave},
                )
            )
        else:
            # Distiller / Publisher / iText / Word — typical issuer processing.
            # Gap is noted only; it does not change which flag or severity.
            gap_days = (modified_at.date() - created_at.date()).days
            soon = gap_days <= 14  # two-week portal-processing window
            timing = "shortly after the issue date" if soon else "well after the issue date"
            findings.append(
                _finding(
                    "META.POSSIBLE_ISSUER_MODIFICATION",
                    "info",
                    (
                        f"Modification date {dates['modified_at']} postdates the creation "
                        f"date {dates['created_at']}, however modification could be from issuer. "
                        f"This change was {timing}."
                    ),
                    {**dates, "gap_days": gap_days, "timing": "shortly_after" if soon else "well_after"},
                )
            )

    # Medium: more than one incremental update generation (%%EOF count - 1).
    # A single extra generation is common; several usually means later editing.
    updates = int(data.get("incremental_updates") or 0)
    if updates > 1:
        findings.append(
            _finding(
                "META.INCREMENTAL_UPDATES",
                "medium",
                "More than one incremental update generation — the file was re-saved after issue.",
                {"incremental_updates": updates},
            )
        )

    # Medium: font subset disagreement or missing embedded fonts.
    if data.get("font_subset_mismatch"):
        findings.append(
            _finding(
                "META.FONT_MISMATCH",
                "medium",
                "Text uses a font absent from the embedded subset, or subsets disagree across a line.",
                {
                    "embedded_fonts": data.get("embedded_fonts") or [],
                    "details": extras.get("font_mismatch_evidence") or [],
                },
            )
        )

    # Info: stripped metadata or image-only scan — confidence only, not score.
    stripped = (
        not producer
        and not creator
        and not created_at
        and not modified_at
        and not data.get("has_xmp")
    )
    image_only = (
        int(extras.get("text_char_count") or 0) == 0
        and int(extras.get("image_xobject_count") or 0) > 0
    )
    if stripped or image_only:
        findings.append(
            _finding(
                "META.NO_METADATA",
                "info",
                "Metadata stripped or file is a flat scan — lowers this module's confidence, not its score.",
                {
                    "producer": producer,
                    "creator": creator,
                    "has_xmp": data.get("has_xmp"),
                    "text_char_count": extras.get("text_char_count"),
                    "image_xobject_count": extras.get("image_xobject_count"),
                    "flat_scan": image_only,
                    "stripped": stripped,
                },
            )
        )

    # Medium: CreationDate after ModDate — clocks / editing that rewrote Info
    # without a coherent timeline.
    if created_at and modified_at and created_at > modified_at:
        findings.append(
            _finding(
                "META.DATE_INCOHERENT",
                "medium",
                (
                    f"Creation timestamp {to_iso_z(created_at)} is later than modification "
                    f"timestamp {to_iso_z(modified_at)}."
                ),
                {"created_at": to_iso_z(created_at), "modified_at": to_iso_z(modified_at)},
            )
        )

    # Medium: timestamps in the future.
    now = datetime.now(timezone.utc)
    for label, dt in (("created_at", created_at), ("modified_at", modified_at)):
        if dt and dt > now:
            findings.append(
                _finding(
                    "META.FUTURE_TIMESTAMP",
                    "medium",
                    f"{label} {to_iso_z(dt)} is in the future.",
                    {label: to_iso_z(dt)},
                )
            )

    # Low: Info dictionary disagrees with XMP on shared fields (one stream was
    # edited and the other left behind).
    info = extras.get("info") or {}
    xmp = extras.get("xmp") or {}
    mismatches = []
    for field in ("producer", "creator", "created_at", "modified_at"):
        left, right = info.get(field), xmp.get(field)
        if left and right and left != right:
            mismatches.append({"field": field, "info": left, "xmp": right})
    if mismatches:
        findings.append(
            _finding(
                "META.XMP_INFO_MISMATCH",
                "low",
                "Document Info dictionary and XMP metadata disagree on one or more fields.",
                {"mismatches": mismatches},
            )
        )

    # Low: object-stream / xref anomalies.
    anomalies = data.get("object_stream_anomalies") or []
    if anomalies:
        findings.append(
            _finding(
                "META.OBJECT_STREAM_ANOMALY",
                "low",
                "Object-stream or cross-reference structure contains anomalies.",
                {"anomalies": anomalies},
            )
        )

    # Low: annotations are unusual on issued credentials.
    if int(data.get("annotation_count") or 0) > 0:
        findings.append(
            _finding(
                "META.ANNOTATIONS_PRESENT",
                "low",
                f"Document contains {data['annotation_count']} annotation(s); credentials are usually flattened.",
                {"annotation_count": data.get("annotation_count")},
            )
        )

    # Medium: encryption limits how complete extraction can be.
    if data.get("encrypted"):
        findings.append(
            _finding(
                "META.ENCRYPTED",
                "medium",
                "PDF is encrypted; metadata and structure checks may be incomplete.",
                {"encrypted": True},
            )
        )

    # Info: exiftool missing — extraction still ran via pikepdf/PyMuPDF.
    exif = extras.get("exiftool") or {}
    if exif.get("available") is False:
        findings.append(
            _finding(
                "META.EXIFTOOL_UNAVAILABLE",
                "info",
                "exiftool was not available; extraction continued with pikepdf and PyMuPDF only.",
                {"error": exif.get("error")},
            )
        )

    findings.sort(key=lambda item: (-SEVERITY_RANK.get(item["severity"], 0), item["code"]))
    return findings  # highest severity first, then code for a stable order
