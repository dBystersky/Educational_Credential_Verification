"""Module registry - the single place a teammate plugs a new module in."""

from app.pipeline.contracts import AnalysisModule
from app.pipeline.modules.image_forensics import ImageForensicsModule
from app.pipeline.modules.ocr_nlp import OcrNlpModule
from app.pipeline.modules.pdf_metadata import PdfMetadataModule

_MODULE_CLASSES: list[type[AnalysisModule]] = [
    PdfMetadataModule,
    ImageForensicsModule,
    OcrNlpModule,
]


def build_modules() -> list[AnalysisModule]:
    return [cls() for cls in _MODULE_CLASSES]


def module_names() -> list[str]:
    return [cls.name for cls in _MODULE_CLASSES]
