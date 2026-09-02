"""Fans one document out across the registered modules and collects results."""

import asyncio
import logging
import time

from app.config import get_settings
from app.pipeline.aggregator import AggregateScore, Weighting, aggregate
from app.pipeline.contracts import (
    AnalysisModule,
    DocumentContext,
    ModuleResult,
    ModuleStatus,
)
from app.pipeline.probe import probe
from app.pipeline.registry import build_modules

logger = logging.getLogger(__name__)


class DocumentAnalysis:
    def __init__(
        self,
        context: DocumentContext,
        results: list[ModuleResult],
        aggregate_score: AggregateScore,
        duration_ms: int,
    ) -> None:
        self.context = context
        self.results = results
        self.aggregate = aggregate_score
        self.duration_ms = duration_ms

    def to_dict(self) -> dict:
        return {
            "document_id": self.context.document_id,
            "filename": self.context.filename,
            "kind": self.context.kind.value,
            "is_native_pdf": self.context.is_native_pdf,
            "page_count": self.context.page_count,
            "duration_ms": self.duration_ms,
            "aggregate": self.aggregate.model_dump(),
            "modules": [r.model_dump() for r in self.results],
        }


async def _run_module(module: AnalysisModule, ctx: DocumentContext) -> ModuleResult:
    """Run one module with a timeout, never letting it break the pipeline."""
    settings = get_settings()
    started = time.perf_counter()

    if not module.applies_to(ctx):
        return ModuleResult.skipped(module.name, "not applicable to this document")

    try:
        result = await asyncio.wait_for(
            module.run(ctx), timeout=settings.module_timeout_seconds
        )
    except TimeoutError:
        return ModuleResult(
            module=module.name,
            status=ModuleStatus.TIMEOUT,
            duration_ms=int((time.perf_counter() - started) * 1000),
            error=f"exceeded {settings.module_timeout_seconds}s",
        )
    except Exception as exc:  # a module bug must not sink the whole analysis
        logger.exception("module %s failed", module.name)
        return ModuleResult(
            module=module.name,
            status=ModuleStatus.ERROR,
            duration_ms=int((time.perf_counter() - started) * 1000),
            error=f"{type(exc).__name__}: {exc}",
        )

    if not result.duration_ms:
        result.duration_ms = int((time.perf_counter() - started) * 1000)
    return result


async def analyse_document(
    ctx: DocumentContext, weighting: Weighting | None = None
) -> DocumentAnalysis:
    started = time.perf_counter()
    ctx = await probe(ctx)

    modules = build_modules()
    results = await asyncio.gather(*(_run_module(m, ctx) for m in modules))

    return DocumentAnalysis(
        context=ctx,
        results=list(results),
        aggregate_score=aggregate(list(results), weighting),
        duration_ms=int((time.perf_counter() - started) * 1000),
    )
