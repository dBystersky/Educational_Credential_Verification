"""PDF metadata & structure analysis (FIT4701 metadata analyser)."""

from .analyzer import MODULE_VERSION, MetadataAnalyzer
from .module import PdfMetadataModule

__all__ = ["MODULE_VERSION", "MetadataAnalyzer", "PdfMetadataModule"]
