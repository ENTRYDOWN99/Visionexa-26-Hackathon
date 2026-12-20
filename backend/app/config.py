"""Application configuration loaded from environment variables and .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ProfileType = Literal["lite", "lite_plus", "standard"]
EmbedBackendType = Literal["sentence_transformers", "ollama", "llama_cpp"]
LLMBackendType = Literal["none", "llama_cpp", "ollama", "gemini"]
TranslationModeType = Literal["off", "pivot", "hybrid"]

# backend/ directory (two levels up from backend/app/config.py)
BACKEND_DIR = Path(__file__).resolve().parent.parent
COLLECTION_NAME = "institutional_docs"


class Settings(BaseSettings):
    """Typed runtime settings for the AI Student Assistance Platform.

    All configuration comes from environment variables or ``backend/.env``.
    No cloud services or external paid APIs are configured or required.
    """

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Profile
    profile: ProfileType = "lite"

    # Embeddings
    embed_backend: EmbedBackendType = "sentence_transformers"
    embed_model: str = "BAAI/bge-m3"
    embed_dim: int = Field(default=1024, gt=0)
    embed_batch_size: int = Field(default=8, ge=1, le=256)

    # Optional LLM (lite_plus / standard only)
    llm_backend: LLMBackendType = "none"
    llm_model: str = ""
    gemini_api_key: str = ""
    llm_ram_budget_gb: float = Field(default=3.0, gt=0)
    generation_timeout_s: int = Field(default=60, ge=5, le=600)
    max_concurrent_generations: int = Field(default=1, ge=1, le=1)

    # Translation (lite_plus / standard only)
    translation_mode: TranslationModeType = "off"

    # Retrieval
    # PROVISIONAL: tuned from real-PDF bge-m3 eval; re-tune as corpus grows.
    confident_distance: float = Field(default=0.4604, gt=0.0, le=2.0)
    max_distance: float = Field(default=0.4948, gt=0.0, le=2.0)
    top_k_retrieve: int = Field(default=8, ge=1, le=50)
    top_k_use: int = Field(default=5, ge=1, le=20)

    # Caps
    max_question_chars: int = Field(default=1000, ge=50, le=10000)
    max_upload_mb: int = Field(default=25, ge=1, le=200)

    # Admin & safety
    admin_password: str = "change-me"
    emergency_contact: str = ""

    # Storage
    database_url: str = "sqlite:///./data/app.db"
    chroma_path: str = "./data/chroma"

    # Tickets & rate limiting
    ticket_age_warn_days: int = Field(default=3, ge=1)
    access_code_max_attempts: int = Field(default=5, ge=1)

    # UI languages (comma-separated string in .env, e.g. "en,hi,mr")
    ui_languages: str = "en,hi,mr"

    # Server-stage FastAPI auth & security (Milestone 7)
    jwt_secret: str = ""
    jwt_access_minutes: int = Field(default=30, ge=1, le=1440)
    jwt_refresh_days: int = Field(default=7, ge=1, le=90)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    api_rate_limit_per_min: int = Field(default=60, ge=1, le=1000)

    # Daily-update document workflow
    change_warn_percent: float = Field(default=30.0, ge=1.0, le=500.0)
    canary_max_fail: int = Field(default=2, ge=0, le=15)
    version_retention: int = Field(default=30, ge=0, le=500)

    # Sole test PDF used by scripts, evaluation runners, benchmarks, and canary checks.
    sample_pdf_path: str = (
        "tests/sample_pdfs/6.9-N-B.Sc.-Information-Technology-Sem.-III-IV_MAJOR.pdf"
    )

    @field_validator("embed_model")
    @classmethod
    def validate_embed_model_non_empty(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("EMBED_MODEL must not be empty.")
        return stripped

    @field_validator("max_distance")
    @classmethod
    def validate_max_distance_ge_confident(cls, value: float, info) -> float:
        confident = info.data.get("confident_distance")
        if confident is not None and value < confident:
            raise ValueError("MAX_DISTANCE must be greater than or equal to CONFIDENT_DISTANCE.")
        return value

    @field_validator("top_k_use")
    @classmethod
    def validate_top_k_use(cls, value: int, info) -> int:
        top_k_retrieve = info.data.get("top_k_retrieve")
        if top_k_retrieve is not None and value > top_k_retrieve:
            raise ValueError("TOP_K_USE must be less than or equal to TOP_K_RETRIEVE.")
        return value

    @field_validator("ui_languages")
    @classmethod
    def validate_ui_languages(cls, value: str) -> str:
        langs = [item.strip() for item in value.split(",") if item.strip()]
        if not langs:
            raise ValueError("UI_LANGUAGES must include at least one language code.")
        return ",".join(langs)

    @property
    def ui_language_list(self) -> list[str]:
        """Return UI_LANGUAGES parsed as a list of non-empty language codes."""
        return [item.strip() for item in self.ui_languages.split(",") if item.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        """Return CORS_ORIGINS parsed as an explicit allow-list."""
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def resolved_chroma_path(self) -> Path:
        """Resolve CHROMA_PATH relative to backend/ when given as a relative path."""
        raw = Path(self.chroma_path)
        return raw if raw.is_absolute() else (BACKEND_DIR / raw).resolve()

    @property
    def uploads_dir(self) -> Path:
        """Return the directory where uploaded PDFs are stored."""
        return (BACKEND_DIR / "data" / "uploads").resolve()

    @property
    def resolved_sample_pdf_path(self) -> Path:
        """Resolve SAMPLE_PDF_PATH relative to backend/ (does not check existence)."""
        raw = Path(self.sample_pdf_path)
        return raw if raw.is_absolute() else (BACKEND_DIR / raw).resolve()

    def require_sample_pdf_path(self) -> Path:
        """Return resolved SAMPLE_PDF_PATH or raise a clear FileNotFoundError if missing."""
        pdf_path = self.resolved_sample_pdf_path
        if not pdf_path.is_file():
            raise FileNotFoundError(
                f"Configured SAMPLE_PDF_PATH not found: {pdf_path}. "
                "Place the test PDF at that path or update SAMPLE_PDF_PATH in .env."
            )
        return pdf_path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance loaded from environment / .env."""
    return Settings()
