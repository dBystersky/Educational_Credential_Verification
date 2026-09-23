"""Rasterisation for ELA - PDF pages at a fixed DPI, or a bare image loaded directly."""

import io

import pymupdf
import pytest
from PIL import Image

from app.pipeline.contracts import DocumentContext
from app.pipeline.modules.ela.render import extract_embedded_images, render_pages


def _pdf_context(tmp_path, pages: int = 1) -> DocumentContext:
    path = tmp_path / "doc.pdf"
    doc = pymupdf.open()
    for _ in range(pages):
        page = doc.new_page()
        page.insert_text((72, 120), "Bachelor of Computer Science", fontsize=14)
    doc.save(path)
    doc.close()
    return DocumentContext(
        document_id="doc-1",
        analysis_id="analysis-1",
        filename="doc.pdf",
        content_type="application/pdf",
        path=str(path),
        is_pdf=True,
        page_count=pages,
    )


def test_a_pdf_is_rendered_one_rgb_image_per_page_at_the_requested_dpi(tmp_path):
    ctx = _pdf_context(tmp_path, pages=2)
    pages = render_pages(ctx, dpi=100)

    assert [p.page for p in pages] == [1, 2]
    for page in pages:
        assert page.image.mode == "RGB"
        # US Letter default page at 100 dpi is 850x1100 px, give or take rounding.
        assert page.image.size[0] > 500
        assert page.image.size[1] > 500
        assert page.points_per_pixel == pytest.approx(72 / 100)


def test_a_bare_image_upload_is_a_single_page_in_pixel_units(tmp_path):
    path = tmp_path / "scan.png"
    Image.new("RGB", (200, 300), (10, 20, 30)).save(path)
    ctx = DocumentContext(
        document_id="doc-2",
        analysis_id="analysis-1",
        filename="scan.png",
        content_type="image/png",
        path=str(path),
        is_pdf=False,
    )

    pages = render_pages(ctx, dpi=200)

    assert len(pages) == 1
    assert pages[0].page == 1
    assert pages[0].image.size == (200, 300)
    assert pages[0].points_per_pixel == 1.0


def test_a_native_pdf_with_no_embedded_images_yields_nothing(tmp_path):
    path = tmp_path / "text_only.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 120), "Bachelor of Computer Science", fontsize=14)
    doc.save(path)
    doc.close()

    assert extract_embedded_images(str(path)) == []


def test_an_embedded_image_is_extracted_with_its_placement_rect(tmp_path):
    path = tmp_path / "with_seal.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 120), "Bachelor of Computer Science", fontsize=14)

    seal = Image.new("RGB", (128, 96), (200, 50, 50))
    buffer = io.BytesIO()
    seal.save(buffer, format="PNG")
    rect = pymupdf.Rect(400, 600, 464, 648)  # placed at 64x48 points on the page
    page.insert_image(rect, stream=buffer.getvalue())
    doc.save(path)
    doc.close()

    embedded = extract_embedded_images(str(path))

    assert len(embedded) == 1
    image = embedded[0]
    assert image.page == 1
    assert image.image.size == (128, 96)  # PNG is lossless - exact pixels preserved
    assert image.x0 == pytest.approx(rect.x0)
    assert image.y0 == pytest.approx(rect.y0)
    assert image.x1 == pytest.approx(rect.x1)
    assert image.y1 == pytest.approx(rect.y1)


def test_a_tiny_embedded_image_is_filtered_out(tmp_path):
    path = tmp_path / "with_bullet_icon.pdf"
    doc = pymupdf.open()
    page = doc.new_page()

    icon = Image.new("RGB", (8, 8), (0, 0, 0))
    buffer = io.BytesIO()
    icon.save(buffer, format="PNG")
    page.insert_image(pymupdf.Rect(72, 72, 80, 80), stream=buffer.getvalue())
    doc.save(path)
    doc.close()

    assert extract_embedded_images(str(path)) == []
