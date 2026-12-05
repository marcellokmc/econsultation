"""Application settings loaded from environment variables (see .env.example)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AGRO SMART FACTORY"
    environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False

    # Application connection: role WITHOUT ownership / BYPASSRLS (RLS enforced).
    database_url: str = "postgresql+psycopg://asf_app:asf_app_dev@localhost:5432/asf_dev"
    # Migration connection: schema owner role.
    database_owner_url: str = "postgresql+psycopg://asf_owner:asf_owner_dev@localhost:5432/asf_dev"
    db_pool_size: int = 10

    redis_url: str | None = None

    jwt_secret: str = Field(default="dev-only-insecure-secret-change-me-0123456789", min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    login_max_attempts: int = 5
    login_lock_minutes: int = 15

    cors_origins: list[str] = ["http://localhost:3000"]

    # Storage
    storage_backend: Literal["local", "s3"] = "local"
    storage_local_path: str = "./var/storage"
    s3_endpoint_url: str | None = None
    s3_bucket: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_region: str | None = None
    max_upload_mb: int = 20

    # AI
    ai_provider: Literal["rule-based", "anthropic", "openai"] = "rule-based"
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-opus-5-5"
    ai_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    ai_refusal_fallback: bool = True
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    ai_max_tool_iterations: int = 6
    forecast_min_history_points: int = 8

    # Integrations
    webhook_url: str | None = None
    webhook_signing_secret: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, v: object) -> object:
        if isinstance(v, str) and not v.startswith("["):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @property
    def is_production(self) -> bool:
        return self.environment in ("production", "staging")


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.is_production and s.jwt_secret.startswith("dev-only"):
        raise RuntimeError("JWT_SECRET must be set in staging/production")
    return s
