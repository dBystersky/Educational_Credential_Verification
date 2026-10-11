"""Runtime configuration. Everything is overridable via environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_ELA_WEIGHTS_DEFAULT = (
    Path(__file__).resolve().parent / "pipeline" / "modules" / "ela" / "weights" / "ela_cnn.pt"
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Educational Credential Verification API"
    environment: str = "development"

    # --- Mongo ---
    mongo_uri: str = "mongodb://mongo:27017"
    mongo_db: str = "credential_verification"

    # --- Uploads ---
    upload_dir: str = "/data/uploads"
    max_upload_bytes: int = 25 * 1024 * 1024  # 25 MB per file
    max_files_per_analysis: int = 10
    allowed_content_types: tuple[str, ...] = (
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/tiff",
    )

    # --- Pipeline ---
    module_timeout_seconds: float = 60.0
    # NFR: a submission must return a result in under 2 minutes.
    analysis_timeout_seconds: float = 110.0

    # Seed weights for the `default` profile. Renormalised over the modules that
    # actually produced a score, so a skipped module does not drag the total
    # down. These are only the starting point - users retune them from the UI,
    # and each report records the weighting it was scored under.
    #
    # Spec rev A started at metadata .35 / ELA .40 / OCR .25. Evaluation v1 found
    # ELA uninformative on documents (AUC 0.46), so v2 cuts it to .10 and gives
    # the remainder to metadata and OCR in their original 35:25 ratio.
    module_weights: dict[str, float] = Field(
        default_factory=lambda: {
            "pdf_metadata": 0.525,
            "image_forensics": 0.10,
            "ocr_nlp": 0.375,
        }
    )
    # Verdict bands over the aggregate AUTHENTICITY score (1.0 = certainly clean).
    # >= 0.70 likely_authentic, 0.50-0.70 inconclusive, < 0.50 likely_forged.
    #
    # Narrower than spec rev A's 0.45-0.75: the system commits to a verdict more
    # often, at the cost of calling borderline documents on weaker evidence.
    band_likely_authentic: float = 0.70
    band_likely_forged: float = 0.50

    cors_origins: tuple[str, ...] = ("http://localhost:5173",)

    # --- Module 3: ELA + CNN (image forensics) ---
    # Path to the trained checkpoint (see pipeline/modules/ela/train.py). Not
    # shipped in the image - the module returns `skipped` until one exists.
    ela_model_path: str = str(_ELA_WEIGHTS_DEFAULT)
    ela_device: str = "cpu"
    ela_render_dpi: int = 200
    ela_jpeg_quality: int = 90
    ela_input_size: int = 224
    # Tamper-probability bands over the CNN's raw output (0 = clean, 1 = tampered).
    ela_decision_threshold: float = 0.5  # >= this -> HIGH finding with regions
    ela_medium_threshold: float = 0.3  # >= this (but below decision) -> MEDIUM finding
    # Grad-CAM activation, normalised to [0, 1], above which a pixel counts
    # toward a "suspect region" bounding box.
    ela_cam_threshold: float = 0.5


@lru_cache
def get_settings() -> Settings:
    return Settings()
