"""PDF metadata & structure analysis.

STUB - owned by the PDF module developer, not Developer 1.

One module covering both the document's metadata and its internal structure.
The name stays `pdf_metadata` even though it does both: they read the same file
with the same libraries, and splitting them meant two modules that always agreed
or always disagreed on the same evidence.

Implement against the contract in app/pipeline/contracts.py. Flag:

  Metadata
  * creation vs modification date inconsistencies (e.g. a 2015 certificate
    created with 2022 software)
  * mismatched or implausible producer / author / creator fields - an image
    editor in the producer string is strong evidence
  * incremental update sections appended after issue, indicating later editing

  Structure (native PDFs only - see applies_to below)
  * orphaned or duplicate objects
  * conflicting / duplicated font definitions, subset mismatches
  * cross-reference table anomalies
  * embedded form fields or annotations inconsistent with an issued credential

Suggested tools: ExifTool (installed in the image as `exiftool`), PyMuPDF
(fitz), pikepdf, pdf-parser.

Populate Finding.regions where an anomaly maps to a page area - the front-end
draws those as the "visual indicator" overlay.

SCORE: return AUTHENTICITY in [0, 1] - 1.0 = certainly clean, 0.0 = certainly
forged. Evidence of tampering LOWERS the score. This is the opposite of a
risk score; an inverted module is valid Python and a wrong verdict.
"""

from app.pipeline.contracts import AnalysisModule, DocumentContext, ModuleResult


class PdfMetadataModule(AnalysisModule):
    name = "pdf_metadata"

    def applies_to(self, ctx: DocumentContext) -> bool:
        # Any PDF, not just native ones. Metadata is readable on a scanned PDF
        # even though its object structure carries nothing - so run, and skip
        # only the structural checks internally when ctx.is_native_pdf is False.
        # Gating the whole module on is_native_pdf would silently drop metadata
        # analysis for every scanned upload.
        return ctx.is_pdf

    async def run(self, ctx: DocumentContext) -> ModuleResult:
        return ModuleResult.skipped(self.name, "not implemented yet")
