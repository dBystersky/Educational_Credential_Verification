"""Weighted aggregation of module scores into a single verdict.

SCORE CONVENTION - authenticity, per the architecture spec rev A:

    0.0 = certainly forged   ·····   1.0 = certainly clean

This is deliberately the *opposite* of a risk score. Every module, threshold and
comparison in this codebase follows this direction. A module that returns a risk
score instead still type-checks and still lands in [0, 1] - it just produces a
confident, plausible, exactly-inverted verdict. Nothing will catch that for you
except tests/test_aggregator.py::test_score_direction_is_authenticity.

Weights are supplied by the caller as a Weighting, not read from global config,
so a user-chosen profile can be applied per analysis and an old report can be
re-scored with new weights without re-running any analyser.
"""

from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel

from app.config import get_settings
from app.pipeline.contracts import ModuleResult, ModuleStatus

DEFAULT_PROFILE = "default"


class Verdict(StrEnum):
    LIKELY_AUTHENTIC = "likely_authentic"
    INCONCLUSIVE = "inconclusive"
    LIKELY_FORGED = "likely_forged"


@dataclass(frozen=True)
class Weighting:
    """One resolved set of weights and verdict bands.

    Frozen because it is snapshotted onto every report: editing a profile must
    never retroactively change a verdict a reviewer has already read.
    """

    profile: str
    weights: dict[str, float]
    likely_authentic_at: float
    likely_forged_below: float

    @classmethod
    def from_settings(cls) -> "Weighting":
        s = get_settings()
        return cls(
            profile=DEFAULT_PROFILE,
            weights=dict(s.module_weights),
            likely_authentic_at=s.band_likely_authentic,
            likely_forged_below=s.band_likely_forged,
        )

    def as_weights_used(self) -> dict:
        """The `weights_used` block stored on the report (spec rev A shape)."""
        return {"profile": self.profile, **{k: round(v, 4) for k, v in self.weights.items()}}


class AggregateScore(BaseModel):
    # Authenticity in [0, 1]; None when no module produced a score.
    score: float | None
    verdict: Verdict
    contributions: dict[str, float]  # module -> weight actually applied
    scored_modules: list[str]
    excluded_modules: dict[str, str]  # module -> why it did not contribute
    weights_used: dict = {}  # snapshot: which profile produced this verdict


def aggregate(
    results: list[ModuleResult], weighting: Weighting | None = None
) -> AggregateScore:
    """Weighted mean of module authenticity scores under `weighting`.

    Weights are renormalised across participating modules only, so skipping ELA
    on a vector-only PDF redistributes its weight rather than scoring it zero -
    which, under this convention, would read as "certainly forged".
    """
    weighting = weighting or Weighting.from_settings()
    weights = weighting.weights

    scored = [r for r in results if r.status == ModuleStatus.OK and r.score is not None]
    excluded = {
        r.module: (r.error or r.status.value)
        for r in results
        if r.status != ModuleStatus.OK or r.score is None
    }

    total_weight = sum(weights.get(r.module, 0.0) for r in scored)
    if not scored or total_weight <= 0:
        return AggregateScore(
            score=None,
            verdict=Verdict.INCONCLUSIVE,
            contributions={},
            scored_modules=[],
            excluded_modules=excluded,
            weights_used=weighting.as_weights_used(),
        )

    contributions = {r.module: weights.get(r.module, 0.0) / total_weight for r in scored}
    score = sum(contributions[r.module] * (r.score or 0.0) for r in scored)

    if score >= weighting.likely_authentic_at:
        verdict = Verdict.LIKELY_AUTHENTIC
    elif score >= weighting.likely_forged_below:
        verdict = Verdict.INCONCLUSIVE
    else:
        verdict = Verdict.LIKELY_FORGED

    return AggregateScore(
        score=round(score, 3),
        verdict=verdict,
        contributions={k: round(v, 4) for k, v in contributions.items()},
        scored_modules=[r.module for r in scored],
        excluded_modules=excluded,
        weights_used=weighting.as_weights_used(),
    )
