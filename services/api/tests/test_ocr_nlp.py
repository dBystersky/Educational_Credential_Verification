"""Tests for Module 4 — OCR + rule-based NLP."""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest

from app.pipeline.contracts import DocKind, DocumentContext, ModuleStatus
from app.pipeline.modules.ocr_nlp import OcrNlpModule
from app.pipeline.ocr_nlp.fields import extract_fields
from app.pipeline.ocr_nlp.rules import run_rules
from app.pipeline.ocr_nlp.score import authenticity_score


def _ctx_for(path: Path, *, native: bool, content_type: str = "application/pdf") -> DocumentContext:
    page_count = 1
    if path.suffix.lower() == ".pdf" and path.exists():
        with pymupdf.open(path) as doc:
            page_count = doc.page_count
    return DocumentContext(
        document_id="doc-test",
        analysis_id="an-test",
        filename=path.name,
        content_type=content_type,
        path=str(path),
        kind=DocKind.CERTIFICATE,
        size_bytes=path.stat().st_size if path.exists() else 0,
        sha256="abc",
        is_pdf=content_type == "application/pdf",
        is_native_pdf=native,
        page_count=page_count,
    )


def _write_pdf(path: Path, text: str) -> Path:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 200), text, fontsize=12)
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def clean_pdf(tmp_path: Path) -> Path:
    text = (
        "Bachelor of Science (Honours)\n"
        "Monash University\n\n"
        "This is to certify that Jane Doe has been awarded the degree.\n"
        "Date: 15 July 2020\n"
        "Graduation Year: 2020"
    )
    return _write_pdf(tmp_path / "clean_certificate.pdf", text)


@pytest.fixture
def mill_pdf(tmp_path: Path) -> Path:
    text = (
        "Bachelor of Arts\n"
        "Almeda University\n\n"
        "Conferred 12 June 2019\n"
    )
    return _write_pdf(tmp_path / "mill_certificate.pdf", text)


@pytest.fixture
def future_year_pdf(tmp_path: Path) -> Path:
    text = (
        "Bachelor of Science\n"
        "Monash University\n\n"
        "Date: 01 January 2099\n"
    )
    return _write_pdf(tmp_path / "future_year.pdf", text)


@pytest.fixture
def sample_watermark_pdf(tmp_path: Path) -> Path:
    text = (
        "SAMPLE Bachelor of Science\n"
        "Monash University\n"
        "This is a specimen certificate only.\n"
        "Date: 15 July 2020\n"
    )
    return _write_pdf(tmp_path / "sample.pdf", text)


@pytest.fixture
def empty_pdf(tmp_path: Path) -> Path:
    path = tmp_path / "empty.pdf"
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def short_duration_pdf(tmp_path: Path) -> Path:
    text = (
        "Bachelor of Engineering\n"
        "University of Melbourne\n"
        "Enrolled in 2020 and graduated 2020\n"
    )
    return _write_pdf(tmp_path / "short_duration.pdf", text)


@pytest.mark.asyncio
async def test_clean_native_pdf_high_authenticity(clean_pdf: Path):
    module = OcrNlpModule()
    result = await module.run(_ctx_for(clean_pdf, native=True))
    assert result.status is ModuleStatus.OK
    assert result.score is not None
    assert result.score >= 0.75
    codes = {f.code for f in result.findings}
    assert "NLP_DIPLOMA_MILL" not in codes
    assert "NLP_CONTENT_LOOKS_COMPLETE" in codes or "NLP_MISSING_DEGREE" not in codes


@pytest.mark.asyncio
async def test_diploma_mill_lowers_score(mill_pdf: Path, clean_pdf: Path):
    module = OcrNlpModule()
    mill = await module.run(_ctx_for(mill_pdf, native=True))
    clean = await module.run(_ctx_for(clean_pdf, native=True))
    assert mill.status is ModuleStatus.OK
    assert clean.score is not None and mill.score is not None
    assert mill.score < clean.score
    assert any(f.code == "NLP_DIPLOMA_MILL" for f in mill.findings)


@pytest.mark.asyncio
async def test_future_year_finding(future_year_pdf: Path):
    module = OcrNlpModule()
    result = await module.run(_ctx_for(future_year_pdf, native=True))
    assert result.status is ModuleStatus.OK
    assert any(f.code == "NLP_FUTURE_YEAR" for f in result.findings)
    assert result.score is not None
    assert result.score < 0.9


@pytest.mark.asyncio
async def test_sample_watermark(sample_watermark_pdf: Path):
    module = OcrNlpModule()
    result = await module.run(_ctx_for(sample_watermark_pdf, native=True))
    assert any(f.code == "NLP_SAMPLE_WATERMARK" for f in result.findings)
    assert result.score is not None
    assert result.score < 0.7


@pytest.mark.asyncio
async def test_empty_pdf_skipped_not_zero(empty_pdf: Path):
    module = OcrNlpModule()
    # Probe would mark this non-native; force OCR path similarly.
    result = await module.run(_ctx_for(empty_pdf, native=False))
    assert result.status is ModuleStatus.SKIPPED
    assert result.score is None


@pytest.mark.asyncio
async def test_missing_file_skipped():
    module = OcrNlpModule()
    ctx = DocumentContext(
        document_id="x",
        analysis_id="y",
        filename="gone.pdf",
        content_type="application/pdf",
        path="/tmp/does-not-exist-credential.pdf",
        is_pdf=True,
        is_native_pdf=True,
        page_count=1,
    )
    result = await module.run(ctx)
    assert result.status is ModuleStatus.SKIPPED
    assert result.score is None


@pytest.mark.asyncio
async def test_short_duration_flagged(short_duration_pdf: Path):
    module = OcrNlpModule()
    result = await module.run(_ctx_for(short_duration_pdf, native=True))
    assert any(f.code == "NLP_DURATION_IMPLAUSIBLE" for f in result.findings)


@pytest.mark.asyncio
async def test_score_direction_clean_beats_forged(clean_pdf: Path, mill_pdf: Path):
    module = OcrNlpModule()
    clean = await module.run(_ctx_for(clean_pdf, native=True))
    forged = await module.run(_ctx_for(mill_pdf, native=True))
    assert clean.score is not None and forged.score is not None
    assert clean.score > forged.score


def test_extract_fields_basic():
    fields = extract_fields(
        "Master of Information Technology\nMonash University\nConferred 2021"
    )
    assert fields.degrees
    assert fields.institutions
    assert 2021 in fields.years


def test_authenticity_score_penalties():
    from app.pipeline.contracts import Finding, Severity

    clean = authenticity_score(
        [
            Finding(
                code="NLP_CONTENT_LOOKS_COMPLETE",
                title="ok",
                detail="ok",
                severity=Severity.INFO,
                confidence=0.7,
            )
        ]
    )
    mill = authenticity_score(
        [
            Finding(
                code="NLP_DIPLOMA_MILL",
                title="mill",
                detail="mill",
                severity=Severity.HIGH,
                confidence=0.95,
            )
        ]
    )
    assert clean == 1.0
    assert mill < 0.5


def test_applies_to_pdf_and_images():
    module = OcrNlpModule()
    pdf = DocumentContext(
        document_id="1",
        analysis_id="1",
        filename="a.pdf",
        content_type="application/pdf",
        path="/x",
        is_pdf=True,
    )
    img = DocumentContext(
        document_id="1",
        analysis_id="1",
        filename="a.png",
        content_type="image/png",
        path="/x",
        is_pdf=False,
    )
    other = DocumentContext(
        document_id="1",
        analysis_id="1",
        filename="a.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        path="/x",
        is_pdf=False,
    )
    assert module.applies_to(pdf) is True
    assert module.applies_to(img) is True
    assert module.applies_to(other) is False


def test_run_rules_unmatched_institution():
    fields = extract_fields(
        "Bachelor of Science\nUniversity of Nowhereville\nDate: 15 July 2020"
    )
    findings = run_rules(fields, words=[])
    codes = {f.code for f in findings}
    assert "NLP_INSTITUTION_UNMATCHED" in codes


def test_letter_spaced_monash_is_recognised():
    """OCR often returns certificate headers as spaced letters."""
    from app.pipeline.ocr_nlp.fields import extract_fields as ef

    spaced = (
        "M O N A S H U N I V E R S I T Y\n"
        "Bachelor of Science\n"
        "John Smith\n"
        "October 2099\n"
        "The honours degree of Lorem Ipsum\n"
    )
    fields = ef(spaced)
    assert "Monash University" in fields.matched_institutions
    findings = run_rules(fields, words=[])
    codes = {f.code for f in findings}
    assert "NLP_INSTITUTION_MATCHED" in codes
    assert "NLP_INSTITUTION_UNMATCHED" not in codes
    assert "NLP_PLACEHOLDER_TEXT" in codes
    assert "NLP_FUTURE_YEAR" in codes
