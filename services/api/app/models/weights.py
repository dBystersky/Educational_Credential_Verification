"""Request/response schemas for user-configurable weight profiles."""

from datetime import datetime

from pydantic import BaseModel, Field


class BandEdges(BaseModel):
    likely_authentic: float = Field(ge=0.0, le=1.0)
    likely_forged: float = Field(ge=0.0, le=1.0)


class WeightProfileIn(BaseModel):
    """Raw weights as the user set them - any non-negative scale.

    They need not sum to 1.0; the server normalises. Sliders reading 40/35/25
    and 4/3.5/2.5 are the same profile.
    """

    weights: dict[str, float] = Field(
        description="module name -> relative weight (>= 0). Omitted modules are 0."
    )
    bands: BandEdges | None = Field(
        default=None, description="Verdict band edges. Defaults to the configured bands."
    )


class WeightProfileOut(BaseModel):
    name: str
    weights: dict[str, float]  # normalised, sums to 1.0
    bands: dict
    updated_at: datetime | None = None
    is_default: bool = False


class RescoreIn(BaseModel):
    """Re-score a finished analysis. Give a saved profile name, or raw weights.

    Recomputes the verdict from the stored module results - no analyser reruns.
    """

    weight_profile: str | None = None
    weights: dict[str, float] | None = None
    bands: BandEdges | None = None
