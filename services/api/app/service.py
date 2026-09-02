"""Analysis lifecycle: create, run, persist.

Analyses currently run in a FastAPI background task. That is fine for MVP
volumes; the NFR of "hundreds of documents" will want a real worker queue
(arq / Celery + Redis). run_analysis() is deliberately queue-agnostic - it takes
an analysis_id and reads its own state from Mongo - so swapping the trigger for
a queue enqueue is a one-line change here and nothing else moves.
"""

import asyncio
import logging
from datetime import UTC, datetime

from app import profiles
from app.config import get_settings
from app.db import get_db
from app.models.analysis import AnalysisStatus
from app.pipeline.aggregator import Weighting, aggregate
from app.pipeline.contracts import DocKind, DocumentContext, ModuleResult
from app.pipeline.orchestrator import analyse_document

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(UTC)


async def create_analysis(
    documents: list[dict],
    weight_profile: str | None = None,
    weights_override: dict[str, float] | None = None,
) -> str:
    """documents: dicts matching DocumentSummary plus a 'path' key.

    The weighting is recorded now and resolved at run time, so the analysis
    remembers what the reviewer asked for. `weights_override` carries an unsaved
    set straight from the sliders and takes precedence over a profile name.
    """
    db = get_db()
    analysis_id = documents[0]["analysis_id"]

    await db.analyses.insert_one(
        {
            "_id": analysis_id,
            "status": AnalysisStatus.QUEUED.value,
            "weight_profile": weight_profile,
            "weights_override": weights_override,
            "created_at": _now(),
            "updated_at": _now(),
            # The `documents` collection keeps the on-disk `path`; this embedded
            # copy is returned straight out of GET /analyses/{id}, so it must not
            # carry an internal container path.
            "documents": [
                {k: v for k, v in d.items() if k not in ("analysis_id", "path")}
                for d in documents
            ],
            "results": [],
            "error": None,
        }
    )
    await db.documents.insert_many(documents)
    return analysis_id


async def run_analysis(analysis_id: str) -> None:
    db = get_db()
    settings = get_settings()

    await db.analyses.update_one(
        {"_id": analysis_id},
        {"$set": {"status": AnalysisStatus.RUNNING.value, "updated_at": _now()}},
    )

    try:
        record = await db.analyses.find_one({"_id": analysis_id}) or {}
        override = record.get("weights_override")
        weighting = (
            profiles.weighting_from_raw(override)
            if override
            else await profiles.resolve(record.get("weight_profile"))
        )
        docs = await db.documents.find({"analysis_id": analysis_id}).to_list(None)
        contexts = [
            DocumentContext(
                document_id=d["document_id"],
                analysis_id=analysis_id,
                filename=d["filename"],
                content_type=d["content_type"],
                path=d["path"],
                kind=DocKind(d.get("kind", DocKind.UNKNOWN.value)),
                size_bytes=d.get("size_bytes", 0),
                sha256=d.get("sha256", ""),
            )
            for d in docs
        ]

        analyses = await asyncio.wait_for(
            asyncio.gather(*(analyse_document(c, weighting) for c in contexts)),
            timeout=settings.analysis_timeout_seconds,
        )

        await db.analyses.update_one(
            {"_id": analysis_id},
            {
                "$set": {
                    "status": AnalysisStatus.COMPLETE.value,
                    "results": [a.to_dict() for a in analyses],
                    "updated_at": _now(),
                }
            },
        )
    except Exception as exc:
        logger.exception("analysis %s failed", analysis_id)
        await db.analyses.update_one(
            {"_id": analysis_id},
            {
                "$set": {
                    "status": AnalysisStatus.FAILED.value,
                    "error": f"{type(exc).__name__}: {exc}",
                    "updated_at": _now(),
                }
            },
        )


async def rescore_analysis(analysis_id: str, weighting: Weighting) -> dict | None:
    """Recompute verdicts for a finished analysis under new weights.

    Reads the stored ModuleResults and re-runs only the aggregation - no module
    is executed again, nothing is re-read from disk. This is what makes the
    weight sliders in the UI feel instant, and it is why module results are
    stored in full rather than collapsed into a score.

    Returns None if the analysis does not exist; raises ValueError if it has no
    results to score (still queued, running, or failed outright).
    """
    db = get_db()
    record = await db.analyses.find_one({"_id": analysis_id})
    if record is None:
        return None
    if not record.get("results"):
        raise ValueError(
            f"Analysis is '{record.get('status')}' and has no module results to re-score."
        )

    rescored = []
    for result in record["results"]:
        modules = [ModuleResult(**m) for m in result.get("modules", [])]
        result["aggregate"] = aggregate(modules, weighting).model_dump()
        rescored.append(result)

    await db.analyses.update_one(
        {"_id": analysis_id},
        {
            "$set": {
                "results": rescored,
                "weight_profile": weighting.profile,
                "updated_at": _now(),
            }
        },
    )
    return await get_analysis(analysis_id)


async def get_analysis(analysis_id: str) -> dict | None:
    doc = await get_db().analyses.find_one({"_id": analysis_id})
    if doc:
        doc["analysis_id"] = doc.pop("_id")
    return doc


async def list_analyses(limit: int = 50) -> list[dict]:
    cursor = get_db().analyses.find().sort("created_at", -1).limit(limit)
    out = []
    async for doc in cursor:
        out.append(
            {
                "analysis_id": doc["_id"],
                "status": doc["status"],
                "created_at": doc["created_at"],
                "updated_at": doc["updated_at"],
                "document_count": len(doc.get("documents", [])),
            }
        )
    return out
