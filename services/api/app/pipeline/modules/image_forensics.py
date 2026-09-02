"""Module 3 - Image forensics (ELA + CNN).

STUB - owned by the Module 3 developer, not Developer 1.
Scheduled for Weeks 17-20 ("Finalise ELA Module & place into pipeline").

Implement against the contract in app/pipeline/contracts.py:
  * render the page / load the image, generate an Error Level Analysis map (Pillow)
  * run the ELA map through the CNN (EfficientNet / PyTorch, CASIA 2.0 trained)
  * return a per-region tampering confidence, with Grad-CAM regions as
    Finding.regions so the front-end can overlay the heatmap

Requires the ML extras: set API_INSTALL_ML=true in .env and `make rebuild`.
Native PDFs have their embedded images extracted with PyMuPDF first.

SCORE: return AUTHENTICITY in [0, 1] - 1.0 = certainly clean, 0.0 = certainly
forged. Evidence of tampering LOWERS the score. This is the opposite of a
risk score; an inverted module is valid Python and a wrong verdict.
"""

from app.pipeline.contracts import AnalysisModule, DocumentContext, ModuleResult


class ImageForensicsModule(AnalysisModule):
    name = "image_forensics"

    def applies_to(self, ctx: DocumentContext) -> bool:
        # Applies to raster uploads and to PDFs (pages are rasterised first).
        return True

    async def run(self, ctx: DocumentContext) -> ModuleResult:
        return ModuleResult.skipped(self.name, "not implemented yet")
