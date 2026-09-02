import json
import uuid

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile, status

from app import profiles
from app.config import get_settings
from app.models.analysis import AnalysisCreated, AnalysisStatus, DocumentSummary
from app.models.weights import RescoreIn
from app.pipeline.contracts import DocKind
from app.service import (
    create_analysis,
    get_analysis,
    list_analyses,
    rescore_analysis,
    run_analysis,
)
from app.storage import save_upload

router = APIRouter(prefix="/api/v1", tags=["analyses"])


@router.post("/analyses", response_model=AnalysisCreated, status_code=status.HTTP_202_ACCEPTED)
async def submit(
    background: BackgroundTasks,
    files: list[UploadFile] = File(..., description="Credential documents to analyse"),
    kinds: list[str] | None = Form(
        None,
        description=(
            "Optional, positional with `files`: certificate | transcript | completion. "
            "Lets the reviewer say which upload is which."
        ),
    ),
    weight_profile: str | None = Form(
        None,
        description="Name of a saved weight profile. Defaults to `default`.",
    ),
    weights: str | None = Form(
        None,
        description=(
            'JSON object of raw module weights, e.g. {"pdf_metadata": 40}. '
            "Unsaved slider positions; takes precedence over weight_profile."
        ),
    ),
) -> AnalysisCreated:
    settings = get_settings()

    weights_override: dict[str, float] | None = None
    if weights:
        try:
            weights_override = json.loads(weights)
            if not isinstance(weights_override, dict):
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail='`weights` must be a JSON object, e.g. {"pdf_metadata": 40}.',
                )
            profiles.weighting_from_raw(weights_override)  # validate before storing
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"`weights` is not valid JSON: {exc}",
            ) from exc
        except profiles.ProfileError as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc
    elif weight_profile:
        try:
            await profiles.resolve(weight_profile)
        except profiles.ProfileError as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc
    if len(files) > settings.max_files_per_analysis:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=f"At most {settings.max_files_per_analysis} files per submission.",
        )

    analysis_id = uuid.uuid4().hex
    documents: list[dict] = []

    for index, upload in enumerate(files):
        stored = await save_upload(upload, analysis_id)
        kind = DocKind.UNKNOWN
        if kinds and index < len(kinds):
            try:
                kind = DocKind(kinds[index])
            except ValueError:
                kind = DocKind.UNKNOWN

        documents.append(
            {
                "analysis_id": analysis_id,
                "document_id": stored.document_id,
                "filename": upload.filename or "unnamed",
                "content_type": upload.content_type or "application/octet-stream",
                "kind": kind.value,
                "size_bytes": stored.size,
                "sha256": stored.sha256,
                "path": stored.path,
            }
        )

    await create_analysis(documents, weight_profile, weights_override)
    background.add_task(run_analysis, analysis_id)

    return AnalysisCreated(
        analysis_id=analysis_id,
        status=AnalysisStatus.QUEUED,
        documents=[
            DocumentSummary(
                **{k: v for k, v in d.items() if k in DocumentSummary.model_fields}
            )
            for d in documents
        ],
    )


@router.get("/analyses")
async def index(limit: int = 50) -> dict:
    return {"analyses": await list_analyses(limit)}


@router.get("/analyses/{analysis_id}")
async def show(analysis_id: str) -> dict:
    record = await get_analysis(analysis_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Analysis not found.")
    return record


@router.post("/analyses/{analysis_id}/rescore")
async def rescore(analysis_id: str, body: RescoreIn) -> dict:
    """Apply different weights to an analysis that has already run.

    Send `weight_profile` for a saved profile, or `weights` for an unsaved set
    (what the weight sliders send while the user is still experimenting). No
    analyser is re-run: only the aggregation is recomputed from stored results.
    """
    if body.weights and body.weight_profile:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Send either weight_profile or weights, not both.",
        )
    try:
        if body.weights is not None:
            bands = body.bands.model_dump() if body.bands else None
            weighting = profiles.weighting_from_raw(body.weights, bands)
        else:
            weighting = await profiles.resolve(body.weight_profile)
    except profiles.ProfileError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    try:
        record = await rescore_analysis(analysis_id, weighting)
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Analysis not found.")
    return record
