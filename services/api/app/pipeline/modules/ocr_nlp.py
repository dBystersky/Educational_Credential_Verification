"""Module 4 - OCR + rule-based NLP checks.

Owned by the Module 4 developer.

- Native PDFs: extract the text layer with PyMuPDF (word boxes for highlights).
- Scanned PDFs / images: Tesseract OCR via pytesseract (already in the API image).
- Rule checks: diploma mills, implausible durations, date issues, institution
  fuzzy match against Australian reference lists (rapidfuzz, with difflib fallback).

SCORE: authenticity in [0, 1] — 1.0 = certainly clean, 0.0 = certainly forged.
Evidence of tampering LOWERS the score. Unassessable documents are skipped with
score=None (never 0.0 for "don't know").

Enable ML extras for pytesseract/rapidfuzz: API_INSTALL_ML=true then rebuild.
Tesseract itself is installed as a system package in every API image.
"""

from __future__ import annotations

import asyncio

from app.pipeline.contracts import AnalysisModule, DocumentContext, ModuleResult
from app.pipeline.ocr_nlp.analyse import analyse_document_text


class OcrNlpModule(AnalysisModule):
    name = "ocr_nlp"

    def applies_to(self, ctx: DocumentContext) -> bool:
        if ctx.is_pdf:
            return True
        return ctx.content_type.startswith("image/")

    async def run(self, ctx: DocumentContext) -> ModuleResult:
        outcome = await asyncio.to_thread(analyse_document_text, ctx)
        return outcome.result
