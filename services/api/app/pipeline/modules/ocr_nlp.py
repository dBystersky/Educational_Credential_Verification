"""Module 4 - OCR + rule-based NLP checks.

STUB - owned by the Module 4 developer, not Developer 1.

Implement against the contract in app/pipeline/contracts.py:
  * extract visible text with Tesseract (pytesseract), or the PDF text layer
    directly when ctx.is_native_pdf
  * apply the rule set: known diploma-mill institution names, implausible degree
    durations, date-format inconsistencies between fields, fuzzy matching of the
    institution name against the reference list (rapidfuzz)

Tesseract is already installed in the API image. spaCy / rapidfuzz live in the
ML extras: set API_INSTALL_ML=true in .env and `make rebuild`.
Tesseract gives word-level boxes - map them into Finding.regions so a flagged
field is highlighted in the UI.

SCORE: return AUTHENTICITY in [0, 1] - 1.0 = certainly clean, 0.0 = certainly
forged. Evidence of tampering LOWERS the score. This is the opposite of a
risk score; an inverted module is valid Python and a wrong verdict.
"""

from app.pipeline.contracts import AnalysisModule, DocumentContext, ModuleResult


class OcrNlpModule(AnalysisModule):
    name = "ocr_nlp"

    async def run(self, ctx: DocumentContext) -> ModuleResult:
        return ModuleResult.skipped(self.name, "not implemented yet")
