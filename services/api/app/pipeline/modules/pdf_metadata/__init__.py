"""PDF metadata & structure analysis.

Pipeline (see ``analyzer.MetadataAnalyzer.run``):

    extract  →  rules  →  Gemini score  →  envelope  →  pipeline ModuleResult

Package layout
--------------
module.py            Pipeline adapter (``PdfMetadataModule``). This is what the
                     registry calls. It runs the analyser off the event loop and
                     maps the FIT4701 JSON envelope onto this project's
                     ``ModuleResult`` so the aggregator/UI keep working.
analyzer.py          Orchestrates one run: fail-fast on missing Gemini key,
                     extract, evaluate findings, ask Gemini for score/summary.
extract.py           Merge pikepdf + PyMuPDF + ExifTool into the ``data`` payload
                     plus ``extras`` the rules need (page text, font evidence).
exiftool_extract.py  Optional third extractor. Missing binary is info, not fatal.
rules.py             Deterministic ``META.*`` findings from extracted fields.
scoring.py           Gemini authenticity score (0–1) plus a 1–2 sentence summary.
                     Heuristic helpers exist for tests and empty-summary fallback.
tool_class.py        Coarse label for Producer/Creator (image editor, office, …).
dates.py             PDF / ISO / face-of-document date parsing and font-name cleanup.
"""

from .analyzer import MODULE_VERSION, MetadataAnalyzer
from .module import PdfMetadataModule

__all__ = ["MODULE_VERSION", "MetadataAnalyzer", "PdfMetadataModule"]
