"""Module 3 - Image forensics (ELA + CNN).

ELA only means something on an image that has real prior JPEG history to
compare against - so what gets fed to the CNN depends on the document:

  - a scanned/photographed document, or a bare image upload: the whole page
    is rasterised at a fixed DPI and analysed directly (render_pages).
  - a native (vector/text) PDF: the page itself was drawn fresh, never
    JPEG-compressed, so whole-page ELA would only pick up text-edge
    anti-aliasing noise - not tampering. Instead, only the raster images
    actually embedded in it (a photo, a seal, a signature scan) are pulled
    out and analysed individually (extract_embedded_images), since those
    specifically do carry real compression history.

Either way, each resulting image goes through Error Level Analysis (a
JPEG-recompression difference map, see ela/ela_map.py), and the ELA map is
classified by an EfficientNet-B0 CNN trained on CASIA 2.0 (ela/cnn.py,
ela/train.py). Grad-CAM on the CNN's last conv layer localises the tampering
into Finding.regions so the front-end can draw the heatmap overlay.

Gracefully degrades in two stages, both as a `skipped` result rather than an
error, per the module contract:
  1. the ML extras (torch/torchvision/scikit-image) are not installed -
     API_INSTALL_ML=false is the default dev image.
  2. the extras are installed but no trained checkpoint exists yet - train one
     with `python -m app.pipeline.modules.ela.train`.

SCORE: return AUTHENTICITY in [0, 1] - 1.0 = certainly clean, 0.0 = certainly
forged. Evidence of tampering LOWERS the score. This is the opposite of a risk
score; an inverted module is valid Python and a wrong verdict. The CNN itself
is trained the more intuitive way round (1 = tampered) - the inversion happens
only at the boundary below.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from app.config import Settings, get_settings
from app.pipeline.contracts import (
    AnalysisModule,
    BoundingBox,
    DocumentContext,
    Finding,
    ModuleResult,
    ModuleStatus,
    Severity,
)
from app.pipeline.modules.ela.render import (
    EmbeddedImage,
    PageImage,
    extract_embedded_images,
    render_pages,
)

logger = logging.getLogger(__name__)

try:
    from app.pipeline.modules.ela.inference import ElaEngine, PageVerdict

    _IMPORT_ERROR: str | None = None
except ImportError as exc:  # torch / torchvision / scikit-image not installed
    ElaEngine = None  # type: ignore[assignment,misc]
    PageVerdict = None  # type: ignore[assignment,misc]
    _IMPORT_ERROR = f"{type(exc).__name__}: {exc}"

# Lazily loaded, shared across requests - the checkpoint is a few hundred MB
# and loading it per-request would dominate the module's own timeout budget.
_ENGINE: ElaEngine | None = None


def _get_engine(settings: Settings) -> ElaEngine | None:
    global _ENGINE
    if _ENGINE is not None:
        return _ENGINE

    weights_path = Path(settings.ela_model_path)
    if not weights_path.is_file():
        return None

    _ENGINE = ElaEngine(  # type: ignore[misc]
        weights_path, device=settings.ela_device, input_size=settings.ela_input_size
    )
    return _ENGINE


@dataclass
class _Unit:
    """One image to run through the CNN, plus how to place its regions back
    onto the page - a scalar DPI conversion for a rasterised page, or an
    embedded image's own placement rect for a native PDF."""

    page: int
    image: Image.Image
    to_page_bbox: Callable[[float, float, float, float], BoundingBox]


def _page_bbox_mapper(page: PageImage) -> Callable[[float, float, float, float], BoundingBox]:
    scale = page.points_per_pixel

    def mapper(x0: float, y0: float, x1: float, y1: float) -> BoundingBox:
        return BoundingBox(page=page.page, x0=x0 * scale, y0=y0 * scale, x1=x1 * scale, y1=y1 * scale)

    return mapper


def _embedded_bbox_mapper(embedded: EmbeddedImage) -> Callable[[float, float, float, float], BoundingBox]:
    width, height = embedded.image.size
    scale_x = (embedded.x1 - embedded.x0) / width
    scale_y = (embedded.y1 - embedded.y0) / height

    def mapper(x0: float, y0: float, x1: float, y1: float) -> BoundingBox:
        return BoundingBox(
            page=embedded.page,
            x0=embedded.x0 + x0 * scale_x,
            y0=embedded.y0 + y0 * scale_y,
            x1=embedded.x0 + x1 * scale_x,
            y1=embedded.y0 + y1 * scale_y,
        )

    return mapper


def _units_for(ctx: DocumentContext, settings: Settings) -> list[_Unit]:
    if ctx.is_pdf and ctx.is_native_pdf:
        return [
            _Unit(page=embedded.page, image=embedded.image, to_page_bbox=_embedded_bbox_mapper(embedded))
            for embedded in extract_embedded_images(ctx.path)
        ]

    return [
        _Unit(page=page.page, image=page.image, to_page_bbox=_page_bbox_mapper(page))
        for page in render_pages(ctx, dpi=settings.ela_render_dpi)
    ]


class ImageForensicsModule(AnalysisModule):
    name = "image_forensics"

    def applies_to(self, ctx: DocumentContext) -> bool:
        # Raster uploads, scanned PDFs (whole page), native PDFs (embedded
        # images only) - all handled by _units_for(), which returns an empty
        # list (-> a clean `skipped` result) when there's nothing to analyse,
        # e.g. a pure-vector PDF with no embedded photos at all.
        return True

    async def run(self, ctx: DocumentContext) -> ModuleResult:
        if ctx.is_pdf and ctx.is_native_pdf:
            # Edits to a native PDF change its text layer, which ELA never sees;
            # scoring its embedded logos/seals only added noise (eval v1: AUC 0.54
            # on native PDFs). Metadata and OCR cover these documents instead.
            return ModuleResult.skipped(
                self.name, "native PDF: text-layer edits are invisible to ELA"
            )

        if ElaEngine is None:
            return ModuleResult.skipped(
                self.name,
                "ML extras not installed - set API_INSTALL_ML=true and rebuild "
                f"({_IMPORT_ERROR})",
            )

        settings = get_settings()
        engine = await asyncio.to_thread(_get_engine, settings)
        if engine is None:
            return ModuleResult.skipped(
                self.name,
                f"no trained CNN weights at {settings.ela_model_path} - train one with "
                "`python -m app.pipeline.modules.ela.train`",
            )

        return await asyncio.to_thread(self._analyse_sync, ctx, engine, settings)

    def _analyse_sync(
        self, ctx: DocumentContext, engine: ElaEngine, settings: Settings
    ) -> ModuleResult:
        try:
            units = _units_for(ctx, settings)
        except Exception as exc:
            logger.exception("ELA rasterisation failed for %s", ctx.filename)
            return ModuleResult(
                module=self.name,
                status=ModuleStatus.ERROR,
                error=f"{type(exc).__name__}: {exc}",
            )

        if not units:
            return ModuleResult.skipped(self.name, "no raster content to analyse")

        findings: list[Finding] = []
        page_probabilities: list[float] = []

        for unit in units:
            verdict = engine.analyse_page(
                unit.page,
                unit.image,
                quality=settings.ela_jpeg_quality,
                cam_threshold=settings.ela_cam_threshold,
            )
            page_probabilities.append(verdict.tamper_probability)
            finding = self._finding_for(unit, verdict, settings)
            if finding is not None:
                findings.append(finding)

        max_tamper_probability = max(page_probabilities)
        return ModuleResult(
            module=self.name,
            status=ModuleStatus.OK,
            score=1.0 - max_tamper_probability,
            findings=findings,
        )

    def _finding_for(self, unit: _Unit, verdict: PageVerdict, settings: Settings) -> Finding | None:
        probability = verdict.tamper_probability
        confidence = min(1.0, abs(probability - 0.5) * 2)

        if probability >= settings.ela_decision_threshold:
            regions = [
                unit.to_page_bbox(x0, y0, x1, y1) for (x0, y0, x1, y1, _cam_score) in verdict.regions
            ]
            return Finding(
                code="IMAGE_FORENSICS_TAMPER_REGION",
                title="Possible image tampering detected",
                detail=(
                    f"Page {unit.page}: the CNN classifier estimated a "
                    f"{probability:.0%} probability of tampering from its JPEG "
                    "recompression error-level analysis."
                ),
                severity=Severity.HIGH,
                confidence=confidence,
                regions=regions,
                evidence={"page": unit.page, "tamper_probability": round(probability, 4)},
            )

        if probability >= settings.ela_medium_threshold:
            return Finding(
                code="IMAGE_FORENSICS_RECOMPRESSION_ANOMALY",
                title="Minor compression inconsistency",
                detail=(
                    f"Page {unit.page}: elevated but inconclusive tamper probability "
                    f"({probability:.0%}) - below the threshold for a confident call."
                ),
                severity=Severity.MEDIUM,
                confidence=confidence,
                evidence={"page": unit.page, "tamper_probability": round(probability, 4)},
            )

        return None
