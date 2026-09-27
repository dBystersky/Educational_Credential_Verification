"""Functional checks for the metadata analyser envelope and pipeline adapter."""

# ruff: noqa: UP017

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from app.pipeline.contracts import DocumentContext, ModuleStatus, Severity
from app.pipeline.modules.pdf_metadata.analyzer import DATA_KEYS, MetadataAnalyzer
from app.pipeline.modules.pdf_metadata.module import PdfMetadataModule
from app.pipeline.modules.pdf_metadata.scoring import heuristic_score, resolve_api_key
from tests.pdf_metadata_fixtures import (
    write_basic,
    write_incremental,
    write_photoshop,
    write_stripped,
)

TEST_API_KEY = "test-api-key"

# Envelope keys required by the FIT4701 architecture contract (plus module summary).
REQUIRED_TOP = {
    "module",
    "version",
    "status",
    "score",
    "confidence",
    "started_at",
    "duration_ms",
    "findings",
    "data",
    "artifacts",
    "error",
    "summary",
}
REQUIRED_DATA = set(DATA_KEYS)


@pytest.fixture(autouse=True)
def mock_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests offline by mocking Gemini with the local heuristic scorer."""

    def fake_gemini(
        data: dict[str, Any],
        findings: list[dict[str, Any]],
        api_key: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        assert resolve_api_key(api_key), "gemini_score must receive an API key"
        return {
            **heuristic_score(findings, data),
            "source": "mock",
            "model": model or "mock-model",
            "error": None,
        }

    monkeypatch.setattr(
        "app.pipeline.modules.pdf_metadata.analyzer.gemini_score", fake_gemini
    )
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)


def assert_envelope(result: dict) -> None:
    """Assert the result matches the FIT4701 ModuleResult contract for this module."""
    assert set(result) == REQUIRED_TOP
    assert result["module"] == "metadata"
    assert result["status"] in {"ok", "failed", "skipped", "timeout"}
    assert isinstance(result["findings"], list)
    assert isinstance(result["artifacts"], list)
    assert set(result["data"]) == REQUIRED_DATA
    if result["status"] == "ok":
        assert result["error"] is None
        assert 0.0 <= result["score"] <= 1.0
        assert 0.0 <= result["confidence"] <= 1.0
        assert result["started_at"].endswith("Z")
        assert isinstance(result["duration_ms"], int)
        assert isinstance(result["summary"], str) and result["summary"].strip()
        for finding in result["findings"]:
            assert set(finding) >= {"code", "severity", "message", "evidence"}
            assert finding["severity"] in {"info", "low", "medium", "high", "critical"}
            assert finding["code"].startswith("META.")
    else:
        assert result["summary"] is None


def context_for(path: Path) -> DocumentContext:
    return DocumentContext(
        document_id="doc-1",
        analysis_id="analysis-1",
        filename=path.name,
        content_type="application/pdf",
        path=str(path),
        is_pdf=True,
        is_native_pdf=True,
        page_count=1,
    )


def test_requires_api_key(tmp_path: Path) -> None:
    """Running without a key must fail before analysis."""
    pdf = write_basic(tmp_path / "needs-key.pdf")
    result = MetadataAnalyzer().run(pdf)
    assert result["status"] == "failed"
    assert result["error"]["type"] == "MissingApiKeyError"
    assert result["score"] is None
    assert result["summary"] is None


def test_photoshop_creator_flags_editor(tmp_path: Path) -> None:
    """Photoshop Creator should raise META.EDITOR_IN_PRODUCER and lower the score."""
    pdf = write_photoshop(tmp_path / "ps.pdf")
    result = MetadataAnalyzer().run(pdf, api_key=TEST_API_KEY)
    assert_envelope(result)
    codes = {f["code"] for f in result["findings"]}
    assert "META.EDITOR_IN_PRODUCER" in codes
    assert result["data"]["tool_class"] == "image_editor"
    assert result["data"]["creator"] and "Photoshop" in result["data"]["creator"]
    assert result["score"] < 0.8


def test_modified_after_issue(tmp_path: Path) -> None:
    """Issuer later-save is POSSIBLE_ISSUER_MODIFICATION; consumer re-save is MODIFIED_AFTER_ISSUE."""
    issuer = write_basic(
        tmp_path / "issuer.pdf",
        created=datetime(2020, 7, 12, tzinfo=timezone.utc),
        modified=datetime(2026, 1, 8, tzinfo=timezone.utc),
    )
    issuer_result = MetadataAnalyzer().run(issuer, api_key=TEST_API_KEY)
    assert_envelope(issuer_result)
    assert "META.POSSIBLE_ISSUER_MODIFICATION" in {f["code"] for f in issuer_result["findings"]}
    assert "META.MODIFIED_AFTER_ISSUE" not in {f["code"] for f in issuer_result["findings"]}

    consumer = write_basic(
        tmp_path / "consumer.pdf",
        producer="macOS Quartz PDFContext",
        creator="Google Chrome",
        created=datetime(2020, 7, 12, tzinfo=timezone.utc),
        modified=datetime(2026, 1, 8, tzinfo=timezone.utc),
    )
    consumer_result = MetadataAnalyzer().run(consumer, api_key=TEST_API_KEY)
    assert_envelope(consumer_result)
    assert "META.MODIFIED_AFTER_ISSUE" in {f["code"] for f in consumer_result["findings"]}


def test_incremental_updates(tmp_path: Path) -> None:
    """Multiple %%EOF generations should raise META.INCREMENTAL_UPDATES."""
    pdf = write_incremental(tmp_path / "inc.pdf")
    result = MetadataAnalyzer().run(pdf, api_key=TEST_API_KEY)
    assert_envelope(result)
    assert result["data"]["incremental_updates"] > 1
    codes = {f["code"] for f in result["findings"]}
    assert "META.INCREMENTAL_UPDATES" in codes


def test_stripped_metadata_is_info_not_score_hit(tmp_path: Path) -> None:
    """META.NO_METADATA must lower confidence only, not the authenticity score."""
    pdf = write_stripped(tmp_path / "none.pdf")
    result = MetadataAnalyzer().run(pdf, api_key=TEST_API_KEY)
    assert_envelope(result)
    no_meta = [f for f in result["findings"] if f["code"] == "META.NO_METADATA"]
    if no_meta:
        assert no_meta[0]["severity"] == "info"
        assert result["confidence"] <= 0.5
        other = [
            f
            for f in result["findings"]
            if f["code"] != "META.NO_METADATA" and f["severity"] != "info"
        ]
        if not other:
            assert result["score"] >= 0.9


def test_clean_word_pdf(tmp_path: Path) -> None:
    """A clean Word-like PDF should succeed without editor findings."""
    pdf = write_basic(tmp_path / "word.pdf")
    result = MetadataAnalyzer().run(pdf, api_key=TEST_API_KEY)
    assert_envelope(result)
    assert result["status"] == "ok"
    assert result["data"]["page_count"] == 1
    assert result["data"]["tool_class"] in {"office", "pdf_library"}
    codes = {f["code"] for f in result["findings"]}
    assert "META.EDITOR_IN_PRODUCER" not in codes


def test_missing_file(tmp_path: Path) -> None:
    """A missing PDF path should return status failed with FileNotFoundError."""
    result = MetadataAnalyzer().run(tmp_path / "nope.pdf", api_key=TEST_API_KEY)
    assert result["status"] == "failed"
    assert result["error"]["type"] == "FileNotFoundError"
    assert result["score"] is None


def test_module_requires_api_key(tmp_path: Path) -> None:
    """The pipeline module must error (not score 0.0) when no Gemini key is set."""
    pdf = write_basic(tmp_path / "needs-key.pdf")
    result = asyncio.run(PdfMetadataModule().run(context_for(pdf)))
    assert result.module == "pdf_metadata"
    assert result.status is ModuleStatus.ERROR
    assert result.score is None
    assert "MissingApiKeyError" in (result.error or "")


def test_module_maps_fit4701_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Pipeline JSON keeps META.* tags, finding messages, and the data payload keys."""
    monkeypatch.setenv("GEMINI_API_KEY", TEST_API_KEY)
    pdf = write_photoshop(tmp_path / "ps.pdf")
    result = asyncio.run(PdfMetadataModule().run(context_for(pdf)))
    dumped = result.model_dump()

    assert dumped["module"] == "pdf_metadata"
    assert dumped["status"] == "ok"
    assert 0.0 <= dumped["score"] <= 1.0
    assert 0.0 <= dumped["confidence"] <= 1.0
    assert dumped["summary"]
    assert set(dumped["data"]) == REQUIRED_DATA
    assert dumped["data"]["tool_class"] == "image_editor"
    assert dumped["artifacts"] == []

    codes = {f["code"] for f in dumped["findings"]}
    assert "META.EDITOR_IN_PRODUCER" in codes
    editor = next(f for f in dumped["findings"] if f["code"] == "META.EDITOR_IN_PRODUCER")
    assert editor["severity"] == Severity.HIGH.value
    assert editor["message"]
    assert editor["detail"] == editor["message"]
    assert "producer" in editor["evidence"]
    assert result.score < 0.8


def test_module_skips_non_pdf() -> None:
    ctx = DocumentContext(
        document_id="doc-1",
        analysis_id="analysis-1",
        filename="scan.png",
        content_type="image/png",
        path="/tmp/scan.png",
        is_pdf=False,
    )
    assert PdfMetadataModule().applies_to(ctx) is False
