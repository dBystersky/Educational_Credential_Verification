"""Text acquisition: native PDF text layer or Tesseract OCR fallback."""

from __future__ import annotations

import logging
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf
from PIL import Image

from app.pipeline.contracts import BoundingBox, DocumentContext

logger = logging.getLogger(__name__)

MAX_PAGES = 5
# Render DPI for OCR; balance quality vs timeout.
OCR_DPI = 150


@dataclass
class WordSpan:
    text: str
    box: BoundingBox


@dataclass
class ExtractedText:
    text: str
    words: list[WordSpan] = field(default_factory=list)
    source: str = "none"  # native_pdf | ocr | none
    pages_processed: int = 0
    error: str | None = None


def _tesseract_available() -> bool:
    return shutil.which("tesseract") is not None


def _ocr_image(image: Image.Image, page_index: int) -> tuple[str, list[WordSpan]]:
    """Run Tesseract on a PIL image; return full text and word boxes."""
    try:
        import pytesseract
    except ImportError:
        logger.warning("pytesseract not installed; OCR unavailable")
        return "", []

    if image.mode != "RGB":
        image = image.convert("RGB")

    data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
    words: list[WordSpan] = []
    parts: list[str] = []
    n = len(data.get("text", []))
    for i in range(n):
        token = (data["text"][i] or "").strip()
        if not token:
            continue
        conf_raw = data.get("conf", ["-1"])[i]
        try:
            conf = float(conf_raw)
        except (TypeError, ValueError):
            conf = -1.0
        if conf < 0:
            continue
        left = float(data["left"][i])
        top = float(data["top"][i])
        width = float(data["width"][i])
        height = float(data["height"][i])
        # image_to_data coords are pixels; approximate PDF points via DPI.
        scale = 72.0 / OCR_DPI
        words.append(
            WordSpan(
                text=token,
                box=BoundingBox(
                    page=page_index,
                    x0=left * scale,
                    y0=top * scale,
                    x1=(left + width) * scale,
                    y1=(top + height) * scale,
                ),
            )
        )
        parts.append(token)

    # Prefer block string for readability; fall back to joined tokens.
    block = pytesseract.image_to_string(image).strip()
    return (block or " ".join(parts)), words


def _extract_native_pdf(path: Path, page_count: int) -> ExtractedText:
    pages = min(page_count or 1, MAX_PAGES)
    parts: list[str] = []
    words: list[WordSpan] = []
    limit = 0
    with pymupdf.open(path) as doc:
        limit = min(pages, doc.page_count)
        for page_index in range(limit):
            page = doc[page_index]
            parts.append(page.get_text("text"))
            # words: (x0, y0, x1, y1, word, block, line, word_no)
            for w in page.get_text("words"):
                token = (w[4] or "").strip()
                if not token:
                    continue
                words.append(
                    WordSpan(
                        text=token,
                        box=BoundingBox(
                            page=page_index,
                            x0=float(w[0]),
                            y0=float(w[1]),
                            x1=float(w[2]),
                            y1=float(w[3]),
                        ),
                    )
                )
    text = "\n".join(parts).strip()
    return ExtractedText(
        text=text,
        words=words,
        source="native_pdf",
        pages_processed=limit,
    )


def _extract_pdf_via_ocr(path: Path, page_count: int) -> ExtractedText:
    if not _tesseract_available():
        return ExtractedText(
            text="",
            source="none",
            error="Tesseract OCR is not available on PATH",
        )

    pages = min(page_count or 1, MAX_PAGES)
    parts: list[str] = []
    words: list[WordSpan] = []
    with pymupdf.open(path) as doc:
        limit = min(pages, doc.page_count)
        for page_index in range(limit):
            page = doc[page_index]
            pix = page.get_pixmap(dpi=OCR_DPI)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            page_text, page_words = _ocr_image(image, page_index)
            if page_text:
                parts.append(page_text)
            words.extend(page_words)
    text = "\n".join(parts).strip()
    return ExtractedText(
        text=text,
        words=words,
        source="ocr",
        pages_processed=limit,
        error=None if text else "OCR returned no content",
    )


def _extract_image_file(path: Path) -> ExtractedText:
    if not _tesseract_available():
        return ExtractedText(
            text="",
            source="none",
            error="Tesseract OCR is not available on PATH",
        )
    try:
        with Image.open(path) as img:
            page_text, page_words = _ocr_image(img, 0)
    except Exception as exc:
        return ExtractedText(text="", source="none", error=f"failed to open image: {exc}")
    return ExtractedText(
        text=page_text,
        words=page_words,
        source="ocr",
        pages_processed=1,
        error=None if page_text else "OCR returned no content",
    )


def extract_text(ctx: DocumentContext) -> ExtractedText:
    """Acquire visible text and word-level regions for one document."""
    path = Path(ctx.path)
    if not path.exists():
        return ExtractedText(text="", source="none", error=f"file not found: {path}")

    if ctx.is_pdf:
        if ctx.is_native_pdf:
            result = _extract_native_pdf(path, ctx.page_count)
            if result.text.strip():
                return result
            # Native probe said text existed but extraction failed — try OCR.
            ocr = _extract_pdf_via_ocr(path, ctx.page_count)
            if ocr.text.strip():
                return ocr
            return ExtractedText(
                text="",
                source="none",
                pages_processed=result.pages_processed,
                error=ocr.error or "no extractable text",
            )
        return _extract_pdf_via_ocr(path, ctx.page_count)

    if ctx.content_type.startswith("image/"):
        return _extract_image_file(path)

    return ExtractedText(
        text="",
        source="none",
        error=f"unsupported content type for OCR/NLP: {ctx.content_type}",
    )


def regions_for_phrase(words: list[WordSpan], phrase: str) -> list[BoundingBox]:
    """Map a phrase to word bounding boxes via case-insensitive subsequence match."""
    if not phrase or not words:
        return []
    tokens = [t for t in phrase.split() if t]
    if not tokens:
        return []
    lower_words = [w.text.lower() for w in words]
    needle = [t.lower().strip(".,;:()[]\"'") for t in tokens]
    n = len(needle)
    for i in range(len(lower_words) - n + 1):
        window = [w.strip(".,;:()[]\"'") for w in lower_words[i : i + n]]
        if window == needle:
            return [words[j].box for j in range(i, i + n)]
    # Single-token fallback: any word containing the phrase
    needle_joined = " ".join(needle)
    hits = [
        w.box
        for w in words
        if needle_joined in w.text.lower() or w.text.lower() in needle_joined
    ]
    return hits[:8]
