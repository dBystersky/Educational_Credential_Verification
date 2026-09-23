"""Runtime configuration. Everything is overridable via environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    # Values are the three-module weights from architecture spec rev A
    # (metadata .35 / ELA .40 / OCR .25).
    module_weights: dict[str, float] = Field(
        default_factory=lambda: {
            "pdf_metadata": 0.35,
            "image_forensics": 0.40,
            "ocr_nlp": 0.25,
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


@lru_cache
def get_settings() -> Settings:
    return Settings()
