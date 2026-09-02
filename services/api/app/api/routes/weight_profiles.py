from fastapi import APIRouter, HTTPException, status

from app import profiles
from app.config import get_settings
from app.models.weights import WeightProfileIn, WeightProfileOut
from app.pipeline.registry import module_names

router = APIRouter(prefix="/api/v1", tags=["weight-profiles"])


@router.get("/weight-profiles", response_model=list[WeightProfileOut])
async def index() -> list[dict]:
    """Every saved profile, normalised. `default` is always present."""
    return await profiles.list_profiles()


@router.get("/weight-profiles/{name}", response_model=WeightProfileOut)
async def show(name: str) -> dict:
    profile = await profiles.get_profile(name)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"No weight profile '{name}'.")
    return profile


@router.put("/weight-profiles/{name}", response_model=WeightProfileOut)
async def upsert(name: str, body: WeightProfileIn) -> dict:
    """Create or update a profile. Weights are normalised server-side.

    Reports already written keep the weights they were scored under - editing a
    profile never rewrites history. Use POST /analyses/{id}/rescore to apply new
    weights to an existing analysis.
    """
    settings = get_settings()
    bands = body.bands
    try:
        return await profiles.save(
            name,
            body.weights,
            likely_authentic_at=(
                bands.likely_authentic if bands else settings.band_likely_authentic
            ),
            likely_forged_below=(
                bands.likely_forged if bands else settings.band_likely_forged
            ),
        )
    except profiles.ProfileError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("/weight-profiles-schema")
async def schema() -> dict:
    """Which module names a profile may weight - what the frontend renders."""
    return {"modules": module_names()}
