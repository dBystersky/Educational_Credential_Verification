"""Positive and negative fixtures for each metadata finding rule."""

# ruff: noqa: UP017

from __future__ import annotations

from app.pipeline.modules.pdf_metadata.rules import evaluate_findings

# Clean baseline used as the negative case for most rules.
BASE_DATA = {
    "producer": "Microsoft Word",
    "creator": "Microsoft Word",
    "created_at": "2020-07-12T09:00:00Z",
    "modified_at": "2020-07-12T09:00:00Z",
    "pdf_version": "1.7",
    "page_count": 1,
    "encrypted": False,
    "has_xmp": True,
    "incremental_updates": 0,
    "embedded_fonts": ["ArialMT", "Calibri"],
    "font_subset_mismatch": False,
    "annotation_count": 0,
    "object_stream_anomalies": [],
    "tool_class": "office",
}

BASE_EXTRAS = {
    "text_char_count": 40,
    "image_xobject_count": 0,
    "font_mismatch_evidence": [],
    "info": {},
    "xmp": {},
    "exiftool": {"available": True, "error": None},
}


def _findings(data=None, extras=None):
    """Run evaluate_findings with optional overrides."""
    payload = dict(BASE_DATA)
    if data:
        payload.update(data)
    extra = dict(BASE_EXTRAS)
    if extras:
        extra.update(extras)
    return evaluate_findings(payload, extra)


def _codes(data=None, extras=None):
    """Return finding codes from evaluate_findings with optional overrides."""
    return {f["code"] for f in _findings(data, extras)}


def _severity(code, data=None):
    """Return severity for the first finding with this code."""
    return next(f["severity"] for f in _findings(data) if f["code"] == code)


def test_editor_in_producer_positive_negative():
    """Image-editor Creator raises META.EDITOR_IN_PRODUCER; clean Word does not."""
    assert "META.EDITOR_IN_PRODUCER" in _codes(
        {
            "producer": "Adobe Photoshop 24.0",
            "creator": "Adobe Photoshop 24.0",
            "tool_class": "image_editor",
        }
    )
    assert "META.EDITOR_IN_PRODUCER" not in _codes()


def test_modified_after_issue_positive_negative():
    """Issuer later-saves use POSSIBLE_ISSUER_MODIFICATION; consumer re-saves stay MODIFIED_AFTER_ISSUE."""
    later = {"modified_at": "2026-01-08T22:41:00Z"}
    assert _severity("META.POSSIBLE_ISSUER_MODIFICATION", later) == "info"  # Word baseline
    well_after = next(
        f for f in _findings(later) if f["code"] == "META.POSSIBLE_ISSUER_MODIFICATION"
    )
    assert well_after["evidence"]["timing"] == "well_after"
    soon = next(
        f
        for f in _findings({"modified_at": "2020-07-20T09:00:00Z"})
        if f["code"] == "META.POSSIBLE_ISSUER_MODIFICATION"
    )
    assert soon["severity"] == "info"
    assert soon["evidence"]["timing"] == "shortly_after"
    assert _severity(
        "META.POSSIBLE_ISSUER_MODIFICATION",
        {**later, "producer": "Acrobat Distiller 25.0 (Windows)", "creator": "PScript5.dll"},
    ) == "info"
    assert "META.MODIFIED_AFTER_ISSUE" not in _codes(later)
    assert _severity(
        "META.MODIFIED_AFTER_ISSUE",
        {**later, "producer": "macOS Quartz PDFContext", "creator": "Google Chrome"},
    ) == "high"
    assert _severity(
        "META.MODIFIED_AFTER_ISSUE",
        {**later, "producer": "Adobe Photoshop 24.0", "creator": "Adobe Photoshop 24.0"},
    ) == "high"
    assert "META.MODIFIED_AFTER_ISSUE" not in _codes()
    assert "META.POSSIBLE_ISSUER_MODIFICATION" not in _codes()


def test_incremental_updates_positive_negative():
    """More than one incremental update raises the finding; 0–1 does not."""
    assert "META.INCREMENTAL_UPDATES" in _codes({"incremental_updates": 3})
    assert "META.INCREMENTAL_UPDATES" not in _codes({"incremental_updates": 1})
    assert "META.INCREMENTAL_UPDATES" not in _codes({"incremental_updates": 0})


def test_font_mismatch_positive_negative():
    """font_subset_mismatch True raises META.FONT_MISMATCH; False does not."""
    assert "META.FONT_MISMATCH" in _codes(
        {"font_subset_mismatch": True},
        {"font_mismatch_evidence": [{"page": 1, "reason": "subset_disagreement_on_line"}]},
    )
    assert "META.FONT_MISMATCH" not in _codes()


def test_no_metadata_positive_negative():
    """Stripped metadata or image-only pages raise META.NO_METADATA; clean data does not."""
    assert "META.NO_METADATA" in _codes(
        {
            "producer": None,
            "creator": None,
            "created_at": None,
            "modified_at": None,
            "has_xmp": False,
        }
    )
    assert "META.NO_METADATA" in _codes(
        extras={"text_char_count": 0, "image_xobject_count": 2}
    )
    assert "META.NO_METADATA" not in _codes()


def test_extra_rules_positive_negative():
    """Extra META.* rules fire on positive fixtures and stay quiet on the clean baseline."""
    assert "META.DATE_INCOHERENT" in _codes(
        {"created_at": "2026-01-08T22:41:00Z", "modified_at": "2024-03-02T09:14:00Z"}
    )
    assert "META.OBJECT_STREAM_ANOMALY" in _codes({"object_stream_anomalies": ["orphan_xref"]})
    assert "META.ANNOTATIONS_PRESENT" in _codes({"annotation_count": 2})
    assert "META.ENCRYPTED" in _codes({"encrypted": True})
    assert "META.XMP_INFO_MISMATCH" in _codes(
        extras={
            "info": {"producer": "Microsoft Word"},
            "xmp": {"producer": "Adobe Photoshop 24.0"},
        }
    )
    clean = _codes()
    assert "META.DATE_INCOHERENT" not in clean
    assert "META.OBJECT_STREAM_ANOMALY" not in clean
    assert "META.ANNOTATIONS_PRESENT" not in clean
    assert "META.ENCRYPTED" not in clean
    assert "META.XMP_INFO_MISMATCH" not in clean
    assert "META.POSSIBLE_ISSUER_MODIFICATION" not in clean
