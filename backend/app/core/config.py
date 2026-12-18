from pathlib import Path

from typing import Annotated
from pydantic import AliasChoices, Field, PositiveInt, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str
    sync_database_url: str = ""
    redis_url: str
    s3_endpoint_url: str | None = Field(
        default=None, validation_alias=AliasChoices("S3_ENDPOINT_URL", "MINIO_ENDPOINT")
    )
    s3_bucket: str = "cloudnexus-resumes"
    s3_region: str = "us-east-1"
    minio_access_key: str | None = None
    minio_secret_key: SecretStr | None = None
    email_provider: str = "auto"
    from_email: str = "hr@localhost"
    smtp_host: str = "127.0.0.1"
    smtp_port: int = 587
    smtp_tls: bool = True
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from_email: str | None = None
    smtp_use_tls: bool | None = None
    frontend_base_url: str = "http://localhost:3000"
    ses_region: str = "us-east-1"
    interview_url: str = "http://localhost:3000/interview"
    llm_provider: str = "ollama"
    openai_model: str = "gpt-4o-mini"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    ollama_timeout_seconds: PositiveInt = 60
    ollama_interactive_timeout_seconds: PositiveInt = 25
    resume_sync_fallback: bool = True
    allow_early_interview_start: bool = False
    stt_provider: str = "openai"
    whisper_model: str = "whisper-1"
    local_whisper_model: str = "base"
    tts_provider: str = "browser"
    tts_model: str = "gpt-4o-mini-tts"
    tts_voice: str = "alloy"
    s3_public_endpoint: str | None = None
    resume_model: str = "gpt-4o-mini"
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
    ]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value):
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def normalize_deployment_urls(self):
        def postgres_url(value: str, driver: str) -> str:
            for prefix in ("postgres://", "postgresql://", "postgresql+asyncpg://", "postgresql+psycopg2://"):
                if value.startswith(prefix):
                    return f"postgresql+{driver}://" + value[len(prefix):]
            raise ValueError("DATABASE_URL must be a PostgreSQL URL")

        source = self.database_url
        self.database_url = postgres_url(source, "asyncpg")
        self.sync_database_url = postgres_url(self.sync_database_url or source, "psycopg2")
        frontend_origin = self.frontend_base_url.rstrip("/")
        if frontend_origin and frontend_origin not in self.cors_origins:
            self.cors_origins = [*self.cors_origins, frontend_origin]
        return self
    jwt_secret_key: SecretStr = Field(min_length=32)
    access_token_minutes: PositiveInt = 15
    refresh_token_days: PositiveInt = 7
    openai_api_key: SecretStr | None = None
    store_interview_audio: bool = False


settings = Settings()
