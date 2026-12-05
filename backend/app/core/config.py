"""Environment-based application settings.

Secrets are typed as ``SecretStr`` so accidental ``repr`` or logging of the
settings object does not print them. The database URL is built on demand and
is not part of the serialized settings.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote_plus, urlparse

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app import __version__

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
AppEnvironment = Literal["development", "test", "production"]


def _env_files() -> tuple[str, ...]:
    if os.getenv("APP_ENV") == "test":
        return ()
    return tuple(path for path in (".env", "../.env") if Path(path).is_file())


def _default_storage_root() -> str:
    return str(Path(__file__).resolve().parents[2] / ".data" / "storage")


_ENV_FILES = _env_files()


class Settings(BaseSettings):
    """Runtime configuration loaded from the environment."""

    model_config = SettingsConfigDict(
        env_file=_ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="CareDocs", min_length=1, max_length=80)
    app_env: AppEnvironment = "development"
    app_version: str = Field(default=__version__, min_length=1, max_length=40)
    backend_host: str = "0.0.0.0"
    backend_port: int = Field(default=8000, ge=1, le=65535)
    frontend_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080"

    postgres_host: str = "localhost"
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_user: str = Field(default="caredocs", min_length=1)
    postgres_password: SecretStr = SecretStr("caredocs")
    postgres_db: str = Field(default="caredocs", min_length=1)
    database_url: str | None = None

    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str | None = None
    celery_worker_concurrency: int = Field(default=2, ge=1, le=32)

    storage_root: str = Field(default_factory=_default_storage_root)
    max_upload_bytes: int = Field(default=200 * 1024 * 1024, ge=1, le=2 * 1024 * 1024 * 1024)

    max_upload_files: int = Field(default=20, ge=1, le=100)
    processing_max_pages: int = Field(default=1000, ge=1, le=5000)
    processing_max_frames: int = Field(default=100, ge=1, le=2000)
    processing_max_sheets: int = Field(default=50, ge=1, le=200)
    processing_max_rows: int = Field(default=20000, ge=1, le=200000)
    processing_csv_batch_rows: int = Field(default=500, ge=1, le=5000)
    processing_max_image_pixels: int = Field(default=20_000_000, ge=1_000_000, le=80_000_000)
    processing_max_zip_bytes: int = Field(default=500_000_000, ge=1, le=2_000_000_000)
    processing_max_zip_ratio: int = Field(default=80, ge=5, le=500)
    processing_task_soft_time_limit_seconds: int = Field(default=900, ge=1, le=7200)
    processing_task_time_limit_seconds: int = Field(default=1200, ge=1, le=10800)
    processing_stale_after_seconds: int = Field(default=1260, ge=30, le=20000)
    readiness_timeout_seconds: float = Field(default=2.0, gt=0, le=10)
    session_ttl_hours: int = Field(default=12, ge=1, le=168)
    session_cookie_secure: bool = False
    login_rate_limit: int = Field(default=10, ge=1, le=1000)
    login_rate_window_seconds: int = Field(default=60, ge=1, le=3600)
    upload_rate_limit: int = Field(default=20, ge=1, le=1000)
    upload_rate_window_seconds: int = Field(default=60, ge=1, le=3600)

    log_level: LogLevel = "INFO"

    # Future AI and OCR integration. Empty values mean "not configured".
    llm_provider: str = ""
    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: SecretStr = SecretStr("")
    embedding_provider: str = "fastembed"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_cache_dir: str = ""
    embedding_batch_size: int = Field(default=8, ge=1, le=32)
    embedding_threads: int = Field(default=1, ge=1, le=4)
    extraction_enabled: bool = False
    llm_timeout_seconds: int = Field(default=60, ge=1, le=300)
    llm_max_input_chars: int = Field(default=12000, ge=500, le=100000)
    llm_max_output_tokens: int = Field(default=2000, ge=100, le=16000)
    extraction_max_concurrency: int = Field(default=1, ge=1, le=8)
    llm_free_tier_only: bool = True
    llm_allow_paid_fallback: bool = False
    llm_max_spend_usd: float = Field(default=0, ge=0, le=0)
    llm_max_requests_per_minute: int = Field(default=20, ge=1, le=1000)
    llm_max_requests_per_day: int = Field(default=500, ge=1, le=100000)
    llm_max_tokens_per_minute: int = Field(default=6000, ge=100, le=1_000_000)
    llm_max_tokens_per_day: int = Field(default=150_000, ge=100, le=10_000_000)
    llm_live_evaluation_enabled: bool = False
    llm_max_evaluation_requests: int = Field(default=30, ge=0, le=100)
    llm_allow_external_document_content: bool = False
    embedding_dimensions: int = Field(default=384, ge=8, le=4096)
    ocr_language: str = "eng"
    ocr_dpi: int = Field(default=200, ge=72, le=400)
    ocr_timeout_seconds: int = Field(default=30, ge=1, le=180)
    ocr_page_segmentation_mode: int = Field(default=6, ge=0, le=13)
    ocr_min_native_chars: int = Field(default=40, ge=1, le=5000)

    @field_validator("frontend_url")
    @classmethod
    def _validate_frontend_url(cls, value: str) -> str:
        _require_http_origin(value, "frontend_url")
        return value.rstrip("/")

    @field_validator("cors_origins")
    @classmethod
    def _validate_cors_origins(cls, value: str) -> str:
        origins = [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        if not origins:
            raise ValueError("At least one CORS origin is required")
        for origin in origins:
            if origin == "*":
                raise ValueError("Wildcard CORS origins are not allowed")
            _require_http_origin(origin, "cors_origins")
        return ",".join(origins)

    @field_validator("redis_url", "celery_broker_url")
    @classmethod
    def _validate_optional_redis_url(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        parsed = urlparse(value)
        if parsed.scheme not in {"redis", "rediss"} or not parsed.netloc:
            raise ValueError("Redis URLs must start with redis:// or rediss://")
        return value

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        parsed = urlparse(value)
        if parsed.scheme not in {"postgresql", "postgresql+psycopg"}:
            raise ValueError("DATABASE_URL must be a PostgreSQL SQLAlchemy URL")
        return value

    @field_validator("ocr_language")
    @classmethod
    def _validate_ocr_language(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or not all(part.isalpha() and len(part) == 3 for part in cleaned.split("+")):
            raise ValueError("OCR_LANGUAGE must be a Tesseract language code such as eng")
        return cleaned

    @model_validator(mode="after")
    def _validate_time_limits(self) -> Settings:
        if self.processing_task_time_limit_seconds <= self.processing_task_soft_time_limit_seconds:
            raise ValueError("The hard task time limit must be greater than the soft time limit")
        if self.processing_stale_after_seconds <= self.processing_task_time_limit_seconds:
            raise ValueError("Stale-job recovery must wait longer than the hard task time limit")
        if self.app_env == "production" and not self.session_cookie_secure:
            raise ValueError("SESSION_COOKIE_SECURE must be true when APP_ENV is production")
        if self.llm_free_tier_only and self.llm_allow_paid_fallback:
            raise ValueError("Paid fallback is not allowed while LLM_FREE_TIER_ONLY is true")
        if self.llm_free_tier_only and self.llm_max_spend_usd > 0:
            raise ValueError("LLM_MAX_SPEND_USD must stay 0 while LLM_FREE_TIER_ONLY is true")
        if self.extraction_enabled and (
            not self.llm_provider.strip()
            or not self.llm_model.strip()
            or not self.llm_api_key.get_secret_value()
        ):
            raise ValueError("Extraction requires LLM_PROVIDER, LLM_MODEL, and LLM_API_KEY")
        if (
            self.extraction_enabled
            and self.llm_free_tier_only
            and self.llm_provider.strip().lower() != "groq"
        ):
            raise ValueError("Free-tier extraction only allows LLM_PROVIDER=groq")
        return self

    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def broker_url(self) -> str:
        return self.celery_broker_url or self.redis_url

    def sqlalchemy_url(self) -> str:
        """Return the SQLAlchemy URL without logging the password."""
        if self.database_url:
            return self.database_url
        user = quote_plus(self.postgres_user)
        password = quote_plus(self.postgres_password.get_secret_value())
        database = quote_plus(self.postgres_db)
        return (
            f"postgresql+psycopg://{user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{database}"
        )


def _require_http_origin(value: str, field_name: str) -> None:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.path not in {"", "/"}:
        raise ValueError(f"{field_name} must be an absolute http(s) origin")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
