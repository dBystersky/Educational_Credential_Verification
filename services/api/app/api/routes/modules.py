from fastapi import APIRouter

from app.config import get_settings
from app.pipeline.registry import build_modules

router = APIRouter(prefix="/api/v1", tags=["modules"])


@router.get("/modules")
async def modules() -> dict:
    """What the pipeline currently knows how to run, and at what weight.

    Handy during the build-out: the team can see at a glance which modules are
    live and which are still stubs.
    """
    settings = get_settings()
    return {
        "modules": [
            {"name": m.name, "weight": settings.module_weights.get(m.name, 0.0)}
            for m in build_modules()
        ],
        "bands": {
            "likely_authentic_at": settings.band_likely_authentic,
            "likely_forged_below": settings.band_likely_forged,
        },
    }
