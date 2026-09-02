"""API-facing request/response schemas for the analysis endpoints."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.pipeline.contracts import DocKind


class AnalysisStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETE = "complete"
    FAILED = "failed"


class DocumentSummary(BaseModel):
    document_id: str
    filename: str
    kind: DocKind
    content_type: str
    size_bytes: int
    sha256: str


class AnalysisCreated(BaseModel):
    analysis_id: str
    status: AnalysisStatus
    documents: list[DocumentSummary]


class AnalysisRecord(BaseModel):
    analysis_id: str
    status: AnalysisStatus
    created_at: datetime
    updated_at: datetime
    documents: list[DocumentSummary] = Field(default_factory=list)
    # One entry per document: the orchestrator's DocumentAnalysis.to_dict().
    results: list[dict] = Field(default_factory=list)
    error: str | None = None
