import pytest

from app.config import get_settings
from app.pipeline.aggregator import Verdict, aggregate
from app.pipeline.contracts import ModuleResult, ModuleStatus


def ok(name: str, score: float) -> ModuleResult:
    return ModuleResult(module=name, status=ModuleStatus.OK, score=score)


def test_score_direction_is_authenticity():
    """The convention guard. If this fails, a module has been written to the
    risk convention (1.0 = tampered) instead of the authenticity convention
    (1.0 = clean). Do not "fix" it by flipping the assertion - fix the module.

    A blatantly forged document: every module is confident the file is dirty,
    so every module returns a score near 0.0.
    """
    forged = [ok("pdf_metadata", 0.05), ok("image_forensics", 0.10), ok("ocr_nlp", 0.02)]
    assert aggregate(forged).verdict is Verdict.LIKELY_FORGED

    # ...and the mirror image: a clean document scores near 1.0.
    clean = [ok("pdf_metadata", 0.95), ok("image_forensics", 0.90), ok("ocr_nlp", 0.98)]
    assert aggregate(clean).verdict is Verdict.LIKELY_AUTHENTIC


def test_no_scored_modules_is_inconclusive():
    result = aggregate([ModuleResult.skipped("pdf_metadata", "n/a")])
    assert result.verdict is Verdict.INCONCLUSIVE
    assert result.score is None
    assert result.excluded_modules == {"pdf_metadata": "n/a"}


def test_weights_renormalise_over_participating_modules():
    """Two of three modules ran. Their weights must be rescaled to span the
    whole range, not leave the score capped at the fraction they happen to
    carry in the profile.
    """
    result = aggregate([ok("pdf_metadata", 1.0), ok("image_forensics", 1.0)])
    assert result.score == 1.0
    assert result.verdict is Verdict.LIKELY_AUTHENTIC
    assert sum(result.contributions.values()) == pytest.approx(1.0)
    # ...and in the profile's own proportion between the two that ran.
    w = get_settings().module_weights
    total = w["pdf_metadata"] + w["image_forensics"]
    assert result.contributions["pdf_metadata"] == pytest.approx(w["pdf_metadata"] / total, abs=1e-4)
    assert result.contributions["image_forensics"] == pytest.approx(w["image_forensics"] / total, abs=1e-4)


def test_banding_thresholds():
    """Bands are 0.50-0.70, and each edge is inclusive at its lower bound:
    a score exactly on an edge belongs to the band above it.
    """
    assert aggregate([ok("pdf_metadata", 0.90)]).verdict is Verdict.LIKELY_AUTHENTIC
    assert aggregate([ok("pdf_metadata", 0.70)]).verdict is Verdict.LIKELY_AUTHENTIC
    assert aggregate([ok("pdf_metadata", 0.69)]).verdict is Verdict.INCONCLUSIVE
    assert aggregate([ok("pdf_metadata", 0.60)]).verdict is Verdict.INCONCLUSIVE
    assert aggregate([ok("pdf_metadata", 0.50)]).verdict is Verdict.INCONCLUSIVE
    assert aggregate([ok("pdf_metadata", 0.49)]).verdict is Verdict.LIKELY_FORGED
    assert aggregate([ok("pdf_metadata", 0.10)]).verdict is Verdict.LIKELY_FORGED


def test_skipped_module_does_not_score_zero():
    """A skipped module must redistribute its weight. Under the authenticity
    convention a 0.0 default would read as "certainly forged" - the failure
    mode this renormalisation exists to prevent.
    """
    results = [ok("pdf_metadata", 0.95), ModuleResult.skipped("image_forensics", "vector-only")]
    aggregated = aggregate(results)
    assert aggregated.score == 0.95
    assert aggregated.verdict is Verdict.LIKELY_AUTHENTIC
    assert "image_forensics" in aggregated.excluded_modules


def test_errored_module_is_excluded_not_scored_zero():
    results = [
        ok("pdf_metadata", 0.9),
        ModuleResult(module="ocr_nlp", status=ModuleStatus.ERROR, error="boom"),
    ]
    aggregated = aggregate(results)
    assert aggregated.score == 0.9
    assert "ocr_nlp" in aggregated.excluded_modules
