"""The contract every analysis module implements.

This file is the seam between Developer 1's pipeline and the forensic modules
owned by the rest of the team. Module authors only need to:

    1. subclass AnalysisModule,
    2. return a ModuleResult from run(),
    3. register the class in app/pipeline/registry.py.

They never touch the orchestrator, the aggregator, or the API layer.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import StrEnum

from pydantic import BaseModel, Field


class Severity(StrEnum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ModuleStatus(StrEnum):
    OK = "ok"
    SKIPPED = "skipped"  # module does not apply to this document
    ERROR = "error"
    TIMEOUT = "timeout"


class DocKind(StrEnum):
    CERTIFICATE = "certificate"
    TRANSCRIPT = "transcript"
    COMPLETION = "completion"
    UNKNOWN = "unknown"


class BoundingBox(BaseModel):
    """Region of a page, in PDF points, origin top-left.

    Drives the "visual indicators of where suspicious activity is" requirement,
    so populate it whenever a finding is localisable.
    """

    page: int
    x0: float
    y0: float
    x1: float
    y1: float


class Finding(BaseModel):
    """One concrete anomaly. Findings are what the reviewer actually reads."""

    code: str  # stable machine id, e.g. "METADATA_DATE_MISMATCH"
    title: str  # short human label
    detail: str  # plain-English explanation for a non-technical reviewer
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    regions: list[BoundingBox] = Field(default_factory=list)
    evidence: dict = Field(default_factory=dict)  # raw values that triggered it


class ModuleResult(BaseModel):
    module: str
    status: ModuleStatus
    # AUTHENTICITY, not risk: 0.0 = certainly forged, 1.0 = certainly clean.
    # Read that twice - it is the opposite of the intuitive "how bad is this"
    # reading, and an inverted module produces a valid float and a confidently
    # wrong verdict that nothing downstream can detect. Evidence of tampering
    # LOWERS this number. None when the module was skipped or failed; the
    # aggregator excludes those rather than scoring them 0.0.
    score: float | None = Field(default=None, ge=0.0, le=1.0)
    findings: list[Finding] = Field(default_factory=list)
    duration_ms: int = 0
    error: str | None = None

    @classmethod
    def skipped(cls, module: str, reason: str) -> ModuleResult:
        return cls(module=module, status=ModuleStatus.SKIPPED, error=reason)


class DocumentContext(BaseModel):
    """Everything a module is given about one uploaded document."""

    document_id: str
    analysis_id: str
    filename: str
    content_type: str
    path: str  # absolute path inside the container, on the shared uploads volume
    kind: DocKind = DocKind.UNKNOWN
    size_bytes: int = 0
    sha256: str = ""
    # Set by the orchestrator's probe step before modules run.
    is_pdf: bool = False
    is_native_pdf: bool = False  # native (has a text layer) vs scanned image-only
    page_count: int = 0


class AnalysisModule(ABC):
    """Base class for the forensic modules."""

    #: must match a key in Settings.module_weights
    name: str = ""

    def applies_to(self, ctx: DocumentContext) -> bool:
        """Return False to skip cheaply - e.g. structure analysis on a photo."""
        return True

    @abstractmethod
    async def run(self, ctx: DocumentContext) -> ModuleResult:
        """Analyse one document.

        Must not raise: the orchestrator catches exceptions and records them as
        ModuleStatus.ERROR, but returning a clean ModuleResult is preferred.
        CPU-bound work belongs in `await asyncio.to_thread(...)` so one module
        cannot block the event loop for the rest of the pipeline.
        """
        raise NotImplementedError
