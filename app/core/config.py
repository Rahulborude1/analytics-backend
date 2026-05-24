"""Application settings, loaded from environment variables.

A single cached `Settings` instance is the source of truth for all configuration.
Access it via `get_settings()` so it is parsed and validated exactly once.
"""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly-typed application configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application --------------------------------------------------------
    environment: Literal["development", "staging", "production"] = "development"
    debug: bool = True
    log_level: str = "INFO"
    project_name: str = "Analytics Platform API"

    # --- API ---------------------------------------------------------------
    api_v1_prefix: str = "/api/v1"
    # `NoDecode` disables pydantic-settings' JSON parsing so the validator below
    # can accept a plain comma-separated string from the environment.
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default=["http://localhost:3000"]
    )

    # --- Database ----------------------------------------------------------
    database_url: str = (
        "postgresql+asyncpg://analytics:analytics@localhost:5432/analytics"
    )

    # --- Redis -------------------------------------------------------------
    redis_url: str = "redis://localhost:6379/0"

    # --- JWT / Security ----------------------------------------------------
    jwt_secret_key: str = "dev-only-insecure-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    # --- Celery ------------------------------------------------------------
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # --- Rate limiting -----------------------------------------------------
    rate_limit_ingest_per_minute: int = 600

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_cors_origins(cls, value: object) -> object:
        """Accept either a comma-separated string or an already-parsed list."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("database_url", mode="after")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        """Force the async driver — Render & Heroku hand out plain `postgres://`."""
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+asyncpg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+asyncpg://", 1)
        return value

    @property
    def sync_database_url(self) -> str:
        """Synchronous SQLAlchemy URL (psycopg) for Celery workers and Alembic offline mode."""
        return self.database_url.replace("+asyncpg", "+psycopg")

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings instance (parsed once, then cached)."""
    return Settings()
