"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATASET_DIR = BASE_DIR / "twiggy_genie_v1"


class Settings(BaseSettings):
    app_name: str = "Twiggy Genie"
    app_env: str = "development"
    secret_key: str = "dev-insecure-secret-change-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440

    database_url: str = f"sqlite:///{(BASE_DIR / 'backend' / 'twiggy_genie.db').as_posix()}"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    delivery_base_minutes: int = 8
    delivery_speed_kmph: float = 24.0
    order_simulator_interval_seconds: int = 10

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000"

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def normalized_database_url(self) -> str:
        """Normalize postgres:// and postgresql:// URLs to explicit postgresql+psycopg2://."""
        if self.database_url.startswith("postgres://"):
            return self.database_url.replace("postgres://", "postgresql+psycopg2://", 1)
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+psycopg2://", 1)
        return self.database_url

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        if self.app_env.strip().lower() == "production":
            secret = self.secret_key.strip()
            if not secret or secret == "dev-insecure-secret-change-in-production" or len(secret) < 32:
                raise ValueError(
                    "Invalid SECRET_KEY for production: must be explicitly set and at least 32 characters long."
                )

            if "database_url" not in self.model_fields_set or not self.database_url.strip():
                raise ValueError("DATABASE_URL must be explicitly configured in production.")

            norm_db = self.normalized_database_url.lower()
            if norm_db.startswith("sqlite"):
                raise ValueError("SQLite DATABASE_URL is not permitted in production; configure PostgreSQL.")
            if not norm_db.startswith(("postgresql://", "postgresql+psycopg2://", "postgresql+psycopg://")):
                raise ValueError("DATABASE_URL in production must be a valid PostgreSQL URL.")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
