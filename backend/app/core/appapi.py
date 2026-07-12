# ==============================================================================
# VisionArchive AI — Central Configuration (appapi.py)
#
# Ensure that your .env file in the root of the project contains the following variables.
# Failure to define required variables will trigger validation errors on startup (Fail-fast).
#
# --- Required Environment Variables ---
# APP_SECRET_KEY=           # Long, random string for JWT signatures
# DATABASE_URL=             # e.g., postgresql://user:password@localhost:5432/visionarchive
# GOOGLE_CLIENT_ID=         # Google OAuth Client ID
# GOOGLE_CLIENT_SECRET=     # Google OAuth Client Secret
# GOOGLE_REDIRECT_URI=      # e.g., http://localhost:8000/api/v1/auth/google/callback
# GEMINI_API_KEY=           # Gemini AI Studio key
#
# --- Optional Environment Variables (With Defaults) ---
# APP_ENV=development       # development | staging | production
# APP_HOST=0.0.0.0          # API Bind Host
# APP_PORT=8000             # API Bind Port
# DEBUG=false               # Enable debug/verbose mode
# REDIS_URL=redis://localhost:6379/0
# CELERY_BROKER_URL=redis://localhost:6379/1
# CELERY_RESULT_BACKEND=redis://localhost:6379/2
# IMAGE_MAX_DIMENSION=1024
# IMAGE_QUALITY=85
# IMAGE_FORMAT=WEBP
# STORAGE_BACKEND=local
# LOCAL_STORAGE_PATH=./storage/uploads
# ==============================================================================

from functools import lru_cache
from typing import List
from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """
    Central Configuration Settings using Pydantic Settings.
    This class consolidates database, message broker, authentication, OAuth,
    and external AI configs into a single source of truth.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application & Network ---
    app_env: str = Field(default="development")
    app_secret_key: str = Field(...)  # Fail-fast
    debug: bool = Field(default=False)
    app_host: str = Field(default="0.0.0.0")
    app_port: int = Field(default=8000)
    app_version: str = "0.1.0"
    app_name: str = "VisionArchive AI"

    # --- Database ---
    database_url: str = Field(...)  # Fail-fast
    db_pool_size: int = Field(default=10)
    db_max_overflow: int = Field(default=20)
    db_echo: bool = Field(default=False)

    # --- Redis & Celery ---
    redis_url: str = Field(default="redis://localhost:6379/0")
    celery_broker_url: str = Field(default="redis://localhost:6379/1")
    celery_result_backend: str = Field(default="redis://localhost:6379/2")

    # --- Google OAuth & Drive ---
    google_client_id: str = Field(...)  # Fail-fast
    google_client_secret: str = Field(...)  # Fail-fast
    google_redirect_uri: str = Field(...)  # Fail-fast

    # --- Gemini AI ---
    gemini_api_key: str = Field(...)  # Fail-fast
    gemini_model: str = Field(default="gemini-1.5-flash")
    gemini_max_tokens: int = Field(default=2048)

    # --- Image Optimization ---
    image_max_dimension: int = Field(default=1024)
    image_quality: int = Field(default=85)
    image_format: str = Field(default="WEBP")

    # --- Storage ---
    storage_backend: str = Field(default="local")
    local_storage_path: str = Field(default="./storage/uploads")
    gcs_bucket_name: str | None = Field(default=None)
    gcs_project_id: str | None = Field(default=None)

    # --- JWT Authentication ---
    jwt_algorithm: str = Field(default="HS256")
    jwt_access_token_expire_minutes: int = Field(default=60)
    jwt_refresh_token_expire_days: int = Field(default=30)

    # --- CORS ---
    allowed_origins: List[str] = Field(default=["http://localhost:3000"])

    @computed_field
    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @computed_field
    @property
    def async_database_url(self) -> str:
        """Ensures asyncpg driver is prefix for SQLAlchemy async engine."""
        url = self.database_url
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return url


@lru_cache
def get_app_settings() -> AppSettings:
    """
    Cached instance getter for AppSettings to avoid re-reading
    the file system or env dict on every call.
    """
    return AppSettings()
