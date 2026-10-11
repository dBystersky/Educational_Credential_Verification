"""Module 3 (ELA + CNN) behaviour.

The heavy, ML-dependent tests are skipped unless the ML extras are installed
(API_INSTALL_ML=true) - the same gate the module itself checks at runtime.
"""

import io

import pymupdf
import pytest
from PIL import Image

pytest.importorskip("torch")
pytest.importorskip("torchvision")
pytest.importorskip("skimage")

import torch  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.pipeline.contracts import DocumentContext, ModuleStatus  # noqa: E402
from app.pipeline.modules import image_forensics  # noqa: E402
from app.pipeline.modules.ela.cnn import ElaCNN  # noqa: E402


def _pdf_context(tmp_path) -> DocumentContext:
    """A scanned-style PDF (is_native_pdf=False) - whole-page rasterisation."""
    path = tmp_path / "doc.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 120), "Bachelor of Computer Science, conferred 2024", fontsize=14)
    doc.save(path)
    doc.close()
    return DocumentContext(
        document_id="doc-1",
        analysis_id="analysis-1",
        filename="doc.pdf",
        content_type="application/pdf",
        path=str(path),
        is_pdf=True,
        page_count=1,
    )


def _native_pdf_context(tmp_path, embed_image: bool) -> tuple[DocumentContext, pymupdf.Rect | None]:
    """A digitally-generated PDF (is_native_pdf=True) - vector text, optionally
    with one embedded raster image at a known placement rect."""
    path = tmp_path / "native.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 120), "Bachelor of Computer Science, conferred 2024", fontsize=14)

    rect = None
    if embed_image:
        seal = Image.new("RGB", (128, 96), (180, 40, 40))
        buffer = io.BytesIO()
        seal.save(buffer, format="PNG")
        rect = pymupdf.Rect(300, 500, 428, 596)
        page.insert_image(rect, stream=buffer.getvalue())

    doc.save(path)
    doc.close()
    ctx = DocumentContext(
        document_id="doc-2",
        analysis_id="analysis-1",
        filename="native.pdf",
        content_type="application/pdf",
        path=str(path),
        is_pdf=True,
        is_native_pdf=True,
        page_count=1,
    )
    return ctx, rect


@pytest.fixture(autouse=True)
def _reset_engine_cache():
    """The module caches its loaded engine at import scope; tests must not leak it."""
    image_forensics._ENGINE = None
    get_settings.cache_clear()
    yield
    image_forensics._ENGINE = None
    get_settings.cache_clear()


async def test_skips_cleanly_when_no_trained_weights_are_present(tmp_path, monkeypatch):
    monkeypatch.setenv("ELA_MODEL_PATH", str(tmp_path / "missing.pt"))

    module = image_forensics.ImageForensicsModule()
    result = await module.run(_pdf_context(tmp_path))

    assert result.status is ModuleStatus.SKIPPED
    assert result.score is None
    assert "no trained CNN weights" in result.error


def _untrained_checkpoint(tmp_path) -> str:
    checkpoint_path = tmp_path / "ela_cnn.pt"
    model = ElaCNN(pretrained_backbone=False)
    torch.save(
        {"model_state": model.state_dict(), "model_version": "test", "input_size": 224},
        checkpoint_path,
    )
    return str(checkpoint_path)


async def test_end_to_end_with_an_untrained_checkpoint_produces_a_well_formed_result(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("ELA_MODEL_PATH", _untrained_checkpoint(tmp_path))
    monkeypatch.setenv("ELA_INPUT_SIZE", "224")

    module = image_forensics.ImageForensicsModule()
    result = await module.run(_pdf_context(tmp_path))

    assert result.status is ModuleStatus.OK
    assert result.score is not None
    assert 0.0 <= result.score <= 1.0

    for finding in result.findings:
        assert finding.code in {
            "IMAGE_FORENSICS_TAMPER_REGION",
            "IMAGE_FORENSICS_RECOMPRESSION_ANOMALY",
        }
        assert 0.0 <= finding.confidence <= 1.0
        for region in finding.regions:
            assert region.page == 1


@pytest.mark.parametrize("embed_image", [False, True])
async def test_a_native_pdf_is_skipped_even_with_embedded_images(tmp_path, monkeypatch, embed_image):
    """Edits to a native PDF live in its text layer, which ELA cannot see - so
    the module steps aside rather than scoring logos and seals."""
    monkeypatch.setenv("ELA_MODEL_PATH", _untrained_checkpoint(tmp_path))

    ctx, _rect = _native_pdf_context(tmp_path, embed_image=embed_image)
    module = image_forensics.ImageForensicsModule()
    result = await module.run(ctx)

    assert result.status is ModuleStatus.SKIPPED
    assert result.score is None
    assert "native PDF" in result.error
