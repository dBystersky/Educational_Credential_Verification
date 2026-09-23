"""Rasterises a document's pages (or loads a bare image) for ELA analysis.

Pure Pillow/PyMuPDF - no ML extras required, so this stays testable in the
default (non-ML) image.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass

import pymupdf
from PIL import Image

from app.pipeline.contracts import DocumentContext

logger = logging.getLogger(__name__)

PDF_POINTS_PER_INCH = 72.0

# Below this, an embedded image is almost certainly a bullet icon, a rule
# line, or a stencil mask - not a photo/seal/signature worth CNN inference.
MIN_EMBEDDED_IMAGE_PX = 64


@dataclass
class PageImage:
    page: int  # 1-indexed
    image: Image.Image  # RGB
    # Multiply a pixel coordinate by this to get a PDF-point one. 1.0 for a
    # bare image upload, where there is no PDF page to map back onto.
    points_per_pixel: float


def render_pages(ctx: DocumentContext, dpi: int) -> list[PageImage]:
    """One RGB image per page, at `dpi`. A non-PDF upload is a single page."""
    if ctx.is_pdf:
        return _render_pdf_pages(ctx.path, dpi)
    return _load_single_image(ctx.path)


def _render_pdf_pages(path: str, dpi: int) -> list[PageImage]:
    points_per_pixel = PDF_POINTS_PER_INCH / dpi
    pages: list[PageImage] = []
    with pymupdf.open(path) as doc:
        for index, page in enumerate(doc):
            pixmap = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
            image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            pages.append(PageImage(page=index + 1, image=image, points_per_pixel=points_per_pixel))
    return pages


def _load_single_image(path: str) -> list[PageImage]:
    image = Image.open(path).convert("RGB")
    return [PageImage(page=1, image=image, points_per_pixel=1.0)]


@dataclass
class EmbeddedImage:
    page: int  # 1-indexed
    image: Image.Image  # RGB
    # Where this image is actually drawn on the page, in PDF points
    # (top-left origin, matching BoundingBox) - not necessarily the full page.
    x0: float
    y0: float
    x1: float
    y1: float


def extract_embedded_images(path: str) -> list[EmbeddedImage]:
    """Raster images actually placed inside a (typically vector) PDF's pages.

    Used instead of whole-page rasterisation for native PDFs: a vector page
    rendered fresh has no prior JPEG compression history for ELA to compare
    against, but a photo/seal/signature embedded inside it does.
    """
    results: list[EmbeddedImage] = []
    with pymupdf.open(path) as doc:
        for page_index, page in enumerate(doc):
            page_number = page_index + 1
            seen_xrefs: set[int] = set()

            for image_info in page.get_images(full=True):
                xref = image_info[0]
                if xref in seen_xrefs:
                    continue
                seen_xrefs.add(xref)

                try:
                    extracted = doc.extract_image(xref)
                    image = Image.open(io.BytesIO(extracted["image"])).convert("RGB")
                except Exception:
                    logger.warning(
                        "could not decode embedded image xref=%s on page %s", xref, page_number
                    )
                    continue

                if min(image.size) < MIN_EMBEDDED_IMAGE_PX:
                    continue

                for rect in page.get_image_rects(xref):
                    results.append(
                        EmbeddedImage(
                            page=page_number,
                            image=image,
                            x0=rect.x0,
                            y0=rect.y0,
                            x1=rect.x1,
                            y1=rect.y1,
                        )
                    )
    return results
