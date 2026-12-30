
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# Project root:
# procureflow-ai/
PROJECT_ROOT = Path(__file__).resolve().parents[4]
ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    """
    Central application configuration.

    Loads and validates environment variables from the project root .env
    file and the process environment.
    """

    # Application
    app_env: str = "development"
    app_name: str = "ProcureFlow AI"
    api_prefix: str = "/api/v1"

    # PostgreSQL
    postgres_db: str = "procureflow"
    postgres_user: str = "procureflow_user"
    postgres_password: str = "change_me_local"
    postgres_port: int = Field(default=5432, ge=1, le=65535)

    database_url: str

    # Redis
    redis_port: int = Field(default=6379, ge=1, le=65535)
    redis_url: str = "redis://localhost:6379/0"

    # MinIO / Object Storage
    minio_root_user: str = "minioadmin"
    minio_root_password: str = "change_me_minio"
    minio_api_port: int = Field(default=9000, ge=1, le=65535)
    minio_console_port: int = Field(default=9001, ge=1, le=65535)
    minio_bucket: str = "procureflow-docs"

    # JWT Security
    secret_key: str = Field(
        validation_alias="JWT_SECRET_KEY",
        min_length=32,
    )
    algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(
        default=60,
        gt=0,
    )

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        validate_default=True,
    )


# Single shared settings instance
settings = Settings()
