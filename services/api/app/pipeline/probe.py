"""Cheap up-front inspection that tells modules what kind of file they got."""

import asyncio
import logging

import pymupdf

from app.pipeline.contracts import DocumentContext

logger = logging.getLogger(__name__)

# A page with fewer than this many extracted characters is treated as scanned
# rather than native - structural forensics has little value on it.
NATIVE_TEXT_CHAR_THRESHOLD = 40


def _probe_sync(ctx: DocumentContext) -> DocumentContext:
    ctx.is_pdf = ctx.content_type == "application/pdf"
    if not ctx.is_pdf:
        return ctx

    try:
        with pymupdf.open(ctx.path) as doc:
            ctx.page_count = doc.page_count
            chars = sum(len(page.get_text().strip()) for page in doc)
            ctx.is_native_pdf = chars >= NATIVE_TEXT_CHAR_THRESHOLD * max(doc.page_count, 1)
    except Exception:
        logger.exception("probe failed for %s", ctx.filename)
        ctx.is_pdf = False

    return ctx


async def probe(ctx: DocumentContext) -> DocumentContext:
    return await asyncio.to_thread(_probe_sync, ctx)
