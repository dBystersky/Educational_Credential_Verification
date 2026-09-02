"""User-configurable weights: normalisation, and their effect on the verdict."""

import pytest

from app.pipeline.aggregator import Verdict, Weighting, aggregate
from app.pipeline.contracts import ModuleResult, ModuleStatus
from app.profiles import ProfileError, normalise, weighting_from_raw


def ok(name: str, score: float) -> ModuleResult:
    return ModuleResult(module=name, status=ModuleStatus.OK, score=score)


def weighting(**weights: float) -> Weighting:
    return weighting_from_raw(weights)


# --- normalisation ------------------------------------------------------------


def test_normalise_scales_to_one():
    out = normalise({"pdf_metadata": 40, "ocr_nlp": 35, "image_forensics": 25})
    assert sum(out.values()) == pytest.approx(1.0)
    assert out["pdf_metadata"] == pytest.approx(0.40)


def test_normalise_is_scale_invariant():
    """Sliders reading 40/35/25 and 4/3.5/2.5 must be the same profile."""
    a = normalise({"pdf_metadata": 40, "ocr_nlp": 35, "image_forensics": 25})
    b = normalise({"pdf_metadata": 4, "ocr_nlp": 3.5, "image_forensics": 2.5})
    assert a == b


def test_omitted_module_is_weighted_zero():
    out = normalise({"pdf_metadata": 1})
    assert out["pdf_metadata"] == pytest.approx(1.0)
    assert out["ocr_nlp"] == 0.0


@pytest.mark.parametrize(
    "weights, message",
    [
        ({"not_a_module": 1}, "Unknown module"),
        ({"pdf_metadata": -1}, "must be >= 0"),
        ({"pdf_metadata": 0, "ocr_nlp": 0}, "above zero"),
    ],
)
def test_normalise_rejects_bad_input(weights, message):
    with pytest.raises(ProfileError, match=message):
        normalise(weights)


# --- weights actually move the verdict ----------------------------------------


def test_weights_change_the_verdict_on_identical_results():
    """The whole point of the feature.

    One module is confident the document is clean, another is confident it is
    forged. Which one the reviewer trusts is a policy choice, not a fact - so
    the same evidence must be able to land on either verdict depending on the
    weights, and the report must record which weighting produced it.
    """
    results = [ok("pdf_metadata", 0.95), ok("image_forensics", 0.05)]

    trust_metadata = aggregate(results, weighting(pdf_metadata=9, image_forensics=1))
    assert trust_metadata.verdict is Verdict.LIKELY_AUTHENTIC

    trust_forensics = aggregate(results, weighting(pdf_metadata=1, image_forensics=9))
    assert trust_forensics.verdict is Verdict.LIKELY_FORGED

    even = aggregate(results, weighting(pdf_metadata=1, image_forensics=1))
    assert even.verdict is Verdict.INCONCLUSIVE


def test_zero_weighted_module_is_excluded_from_the_score():
    """Setting a slider to zero must switch a module off, not silently keep it."""
    results = [ok("pdf_metadata", 0.95), ok("image_forensics", 0.05)]
    only_metadata = aggregate(results, weighting(pdf_metadata=1, image_forensics=0))
    assert only_metadata.score == pytest.approx(0.95)
    assert only_metadata.verdict is Verdict.LIKELY_AUTHENTIC


def test_report_records_the_weighting_that_produced_it():
    result = aggregate([ok("pdf_metadata", 0.9)], weighting(pdf_metadata=3, ocr_nlp=1))
    used = result.weights_used
    assert used["profile"] == "custom"
    assert used["pdf_metadata"] == pytest.approx(0.75)
    assert used["ocr_nlp"] == pytest.approx(0.25)


def test_custom_bands_move_the_verdict():
    results = [ok("pdf_metadata", 0.80)]
    default = aggregate(results, weighting(pdf_metadata=1))
    assert default.verdict is Verdict.LIKELY_AUTHENTIC

    strict = weighting_from_raw(
        {"pdf_metadata": 1}, {"likely_authentic": 0.90, "likely_forged": 0.45}
    )
    assert aggregate(results, strict).verdict is Verdict.INCONCLUSIVE
