"""MongoDB connection lifecycle and index setup."""

import logging

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.config import get_settings

logger = logging.getLogger(__name__)

_client: AsyncIOMotorClient | None = None


async def connect() -> AsyncIOMotorDatabase:
    global _client
    settings = get_settings()
    _client = AsyncIOMotorClient(settings.mongo_uri, uuidRepresentation="standard")
    db = _client[settings.mongo_db]
    await _ensure_indexes(db)
    logger.info("connected to mongo db=%s", settings.mongo_db)
    return db


async def disconnect() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None


def get_db() -> AsyncIOMotorDatabase:
    if _client is None:
        raise RuntimeError("Mongo client not initialised; call connect() on startup")
    return _client[get_settings().mongo_db]


async def ping() -> bool:
    try:
        await get_db().command("ping")
        return True
    except Exception:
        logger.exception("mongo ping failed")
        return False


async def _ensure_indexes(db: AsyncIOMotorDatabase) -> None:
    await db.analyses.create_index("created_at")
    await db.analyses.create_index("status")
    await db.documents.create_index("analysis_id")
    await db.documents.create_index("sha256")
    # weight_profiles is keyed by profile name as _id - no extra index needed.
