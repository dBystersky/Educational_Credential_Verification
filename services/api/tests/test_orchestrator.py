"""End-to-end exercise of the pipeline spine using fake modules.

The four real modules are owned by other developers and are stubs today. These
doubles let the orchestrator, probe and aggregator be tested on their own -
error isolation, timeouts, applies_to skipping, weight renormalisation - without
waiting on anyone else's module, and without those tests breaking later when the
real modules land.
"""

import asyncio

import pymupdf
import pytest

from app.pipeline import orchestrator
from app.pipeline.aggregator import Verdict
from app.pipeline.contracts import (
    AnalysisModule,
    DocumentContext,
    Finding,
    ModuleResult,
    ModuleStatus,
    Severity,
)


class ScoringModule(AnalysisModule):
    name = "pdf_metadata"

    def __init__(self, score: float = 0.8) -> None:
        self._score = score

    async def run(self, ctx: DocumentContext) -> ModuleResult:
        return ModuleResult(
            module=self.name,
            status=ModuleStatus.OK,
            score=self._score,
            findings=[
                Finding(
                    code="FAKE_FINDING",
                    title="Fake finding",
                    detail="Emitted by a test double.",
                    severity=Severity.HIGH,
                    confidence=self._score,
                )
            ],
        )


class ExplodingModule(AnalysisModule):
    name = "image_forensics"

    async def run(self, ctx: DocumentContext) -> ModuleResult:
        raise RuntimeError("module blew up")


class HangingModule(AnalysisModule):
    name = "image_forensics"

    async def run(self, ctx: DocumentContext) -> ModuleResult:
        await asyncio.sleep(30)
        raise AssertionError("should have timed out")


class NotApplicableModule(AnalysisModule):
    name = "ocr_nlp"

    def applies_to(self, ctx: DocumentContext) -> bool:
        return False

    async def run(self, ctx: DocumentContext) -> ModuleResult:
        raise AssertionError("should not have been run")


@pytest.fixture
def native_pdf(tmp_path):
    path = tmp_path / "credential.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 120), "Bachelor of Computer Science, conferred 2024", fontsize=14)
    doc.save(path)
    doc.close()
    return str(path)


def context_for(path: str) -> DocumentContext:
    return DocumentContext(
        document_id="doc-1",
        analysis_id="analysis-1",
        filename="credential.pdf",
        content_type="application/pdf",
        path=path,
    )


async def test_probe_identifies_a_native_pdf(native_pdf, monkeypatch):
    monkeypatch.setattr(orchestrator, "build_modules", lambda: [])
    result = await orchestrator.analyse_document(context_for(native_pdf))

    assert result.context.is_pdf is True
    assert result.context.is_native_pdf is True
    assert result.context.page_count == 1


async def test_one_module_failing_does_not_sink_the_analysis(native_pdf, monkeypatch):
    monkeypatch.setattr(
        orchestrator,
        "build_modules",
        lambda: [ScoringModule(), ExplodingModule(), NotApplicableModule()],
    )
    result = await orchestrator.analyse_document(context_for(native_pdf))

    by_name = {r.module: r for r in result.results}
    assert by_name["pdf_metadata"].status is ModuleStatus.OK
    assert by_name["image_forensics"].status is ModuleStatus.ERROR
    assert "module blew up" in by_name["image_forensics"].error
    assert by_name["ocr_nlp"].status is ModuleStatus.SKIPPED

    # The one module that scored carries the whole weight, rather than the two
    # non-scoring modules dragging the result toward Low.
    assert result.aggregate.score == 0.8
    assert result.aggregate.verdict is Verdict.LIKELY_AUTHENTIC
    assert result.aggregate.contributions == {"pdf_metadata": 1.0}


async def test_a_hanging_module_is_timed_out(native_pdf, monkeypatch):
    from app.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("MODULE_TIMEOUT_SECONDS", "0.2")
    monkeypatch.setattr(orchestrator, "build_modules", lambda: [HangingModule()])

    try:
        result = await orchestrator.analyse_document(context_for(native_pdf))
    finally:
        get_settings.cache_clear()

    assert result.results[0].status is ModuleStatus.TIMEOUT
    assert result.aggregate.verdict is Verdict.INCONCLUSIVE


async def test_all_modules_stubbed_out_is_inconclusive_not_low(native_pdf, monkeypatch):
    """Today's real state: nothing implemented must not read as 'looks legitimate'."""
    monkeypatch.setattr(orchestrator, "build_modules", lambda: [NotApplicableModule()])
    result = await orchestrator.analyse_document(context_for(native_pdf))

    assert result.aggregate.score is None
    assert result.aggregate.verdict is Verdict.INCONCLUSIVE
