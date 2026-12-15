"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized settings for the RetainIQ FastAPI backend.

    Values are read from environment variables or a `.env` file.
    No secrets are hardcoded here.
    """

    app_name: str = "RetainIQ API"
    app_version: str = "0.1.0"
    environment: str = "development"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173"

    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "retainiq"
    mongodb_server_selection_timeout_ms: int = 5000

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_timeout_ms: int = 30000
    gemini_max_retries: int = 3
    gemini_retry_base_delay: float = 1.0
    gemini_temperature: float = 0.2

    chroma_persist_dir: str = "./chroma_data"
    chroma_collection_name: str = "retainiq_knowledge_base"
    rag_chunk_size: int = 800
    rag_chunk_overlap: int = 150
    rag_default_top_k: int = 4
    rag_max_upload_bytes: int = 10 * 1024 * 1024

    agent_max_tool_steps: int = 6
    agent_max_calls_per_step: int = 5

    auth_secret_key: str = "dev-only-retainiq-secret-change-in-production"
    auth_token_expire_minutes: int = 480
    auth_access_passcode: str | None = None

    churn_weight_cancellation: int = 30
    churn_weight_competitor: int = 25
    churn_weight_billing_friction: int = 15
    churn_weight_reliability: int = 15
    churn_weight_support_dissatisfaction: int = 12
    churn_weight_default_indicator: int = 10
    churn_weight_sentiment_negative: int = 15
    churn_weight_sentiment_neutral: int = 5
    churn_weight_urgency_critical: int = 20
    churn_weight_urgency_high: int = 12
    churn_weight_urgency_medium: int = 5
    churn_weight_repeat_negative_trend: int = 10
    churn_low_max: int = 30
    churn_medium_max: int = 60

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
