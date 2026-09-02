from fastapi import APIRouter

from app.config import get_settings
from app.db import ping

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    mongo_ok = await ping()
    return {
        "status": "ok" if mongo_ok else "degraded",
        "environment": get_settings().environment,
        "mongo": "up" if mongo_ok else "down",
    }
