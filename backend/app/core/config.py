"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly-typed application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "TracePilot"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"

    # Security
    secret_key: str = Field(
        default="dev-only-insecure-secret-key-change-in-production-32chars",
        min_length=32,
    )
    access_token_expire_minutes: int = Field(default=30, ge=5, le=1440)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=90)
    jwt_algorithm: str = "HS256"

    # Database (PostgreSQL in production, SQLite fallback for local dev without Docker)
    database_url: str = "sqlite+aiosqlite:///./tracepilot.db"

    # Redis (optional; in-memory fallback used if unset)
    redis_url: str = ""

    # Telemetry & Retention
    telemetry_retention_hours: int = Field(default=168, ge=1, le=8760)
    max_ingest_batch_size: int = Field(default=500, ge=1, le=5000)
    max_payload_bytes: int = Field(default=1_048_576, ge=1024, le=10_485_760)

    # CORS & Rate Limiting
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    rate_limit_per_minute: int = Field(default=120, ge=10, le=10000)

    # OpenTelemetry & OTLP Gateway
    otel_enabled: bool = True
    otel_exporter_otlp_endpoint: str = ""
    otlp_require_tls: bool = False
    trusted_proxies: str = ""
    otlp_rate_limit_per_minute: int = Field(default=600, ge=10, le=100000)
    otlp_rate_limit_fail_open: bool = True
    otlp_default_daily_quota: int = Field(default=100_000, ge=100, le=100_000_000)
    otlp_freshness_window_seconds: int = Field(default=300, ge=30, le=86400)
    metrics_auth_token: str = ""
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=20, ge=0, le=200)
    db_pool_timeout: float = Field(default=5.0, ge=0.5, le=60.0)
    db_pool_recycle: int = Field(default=1800, ge=60, le=86400)

    # Anomaly Detection
    detection_enabled: bool = True
    detection_interval_seconds: int = Field(default=30, ge=5, le=3600)

    # Optional LLM Provider & Investigation Bounds
    llm_provider: Literal["none", "deterministic", "ollama", "gemini", "openai", "anthropic"] = (
        "none"
    )
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"
    external_llm_model: str = ""
    gemini_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    investigation_timeout_seconds: int = Field(default=45, ge=5, le=300)
    investigation_max_steps: int = Field(default=12, ge=3, le=30)
    investigation_max_llm_calls: int = Field(default=2, ge=1, le=5)

    @field_validator("secret_key")
    @classmethod
    def validate_secret_key_in_prod(cls, v: str, info: object) -> str:
        """Ensure production deployments do not use the default development key."""
        data = getattr(info, "data", {})
        if data.get("app_env") == "production" and "dev-only-insecure" in v:
            raise ValueError("SECRET_KEY must be explicitly set in production")
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
