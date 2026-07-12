"""
VisionArchive AI — Backend Application Settings
Uses pydantic-settings to load from .env with type validation.
"""
from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Proje kök dizinini dinamik olarak bul (.env her zaman burada)
# backend/app/core/config.py → backend/app/core/ → backend/app/ → backend/ → proje kökü
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_ENV_FILE = _PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    """
    All configuration is sourced from environment variables (or .env file).
    Never hard-code secrets — always add new credentials here.
    """

    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",  # Ignore unknown env vars silently
    )

    # --- Application ---
    app_env: str = Field(default="development")
    app_secret_key: str = Field(...)  # Required — no default forces explicit config
    debug: bool = Field(default=False)
    app_version: str = "0.1.0"
    app_name: str = "VisionArchive AI"

    # --- Database ---
    database_url: str = Field(...)
    db_pool_size: int = Field(default=10)
    db_max_overflow: int = Field(default=20)
    db_echo: bool = Field(default=False)  # Set True only in dev for SQL logs

    # --- Redis ---
    redis_url: str = Field(default="redis://localhost:6379/0")
    celery_broker_url: str = Field(default="redis://localhost:6379/1")
    celery_result_backend: str = Field(default="redis://localhost:6379/2")

    # --- Google OAuth & Drive ---
    google_client_id: str = Field(...)
    google_client_secret: str = Field(...)
    google_redirect_uri: str = Field(...)

    # --- Gemini AI ---
    gemini_api_key: str = Field(...)
    gemini_model: str = Field(default="gemini-1.5-flash")
    gemini_max_tokens: int = Field(default=2048)

    # --- Image Optimization (Token Efficiency) ---
    image_max_dimension: int = Field(default=1024)
    image_quality: int = Field(default=85)
    image_format: str = Field(default="WEBP")

    # --- Storage ---
    storage_backend: str = Field(default="local")
    local_storage_path: str = Field(default="./storage/uploads")
    gcs_bucket_name: str | None = Field(default=None)
    gcs_project_id: str | None = Field(default=None)

    # --- JWT ---
    jwt_algorithm: str = Field(default="HS256")
    jwt_access_token_expire_minutes: int = Field(default=60)
    jwt_refresh_token_expire_days: int = Field(default=30)

    # --- CORS ---
    allowed_origins: list[str] = Field(default=["http://localhost:3000"])

    # --- Frontend ---
    frontend_url: str = Field(default="http://localhost:3000")

    @computed_field
    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @computed_field
    @property
    def async_database_url(self) -> str:
        """Ensures asyncpg driver prefix for SQLAlchemy async engine."""
        url = self.database_url
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return url


@lru_cache
def get_settings() -> Settings:
    """
    Cached singleton — settings are read once and reused across the app.
    FastAPI dependency injection: Depends(get_settings)
    """
    return Settings()
