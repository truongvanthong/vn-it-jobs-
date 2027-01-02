from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str | None = Field(default=None, alias="DATABASE_URL")
    postgres_host: str = Field(default="postgres", alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5432, alias="POSTGRES_PORT")
    postgres_db: str = Field(default="vn_it_jobs", alias="POSTGRES_DB")
    postgres_user: str = Field(default="vn_it_jobs", alias="POSTGRES_USER")
    postgres_password: str = Field(default="vn_it_jobs_local_dev", alias="POSTGRES_PASSWORD")
    postgres_sslmode: str = Field(default="prefer", alias="POSTGRES_SSLMODE")
    app_user_agent: str = Field(
        default="VN-IT-Job-Market-Platform/0.1 (+https://github.com/vn-it-jobs)",
        alias="APP_USER_AGENT",
    )
    tz: str = Field(default="Asia/Ho_Chi_Minh", alias="TZ")
    alert_webhook_url: str | None = Field(default=None, alias="ALERT_WEBHOOK_URL")
    cors_origins: str = Field(default="*", alias="CORS_ORIGINS")

    # Phase 7 (RAG): Qdrant + Google Gemini API (Free Tier)
    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.5-flash-lite", alias="GEMINI_MODEL")
    gemini_embedding_model: str = Field(
        default="gemini-embedding-001", alias="GEMINI_EMBEDDING_MODEL"
    )
    qdrant_url: str = Field(default="http://qdrant:6333", alias="QDRANT_URL")
    qdrant_api_key: str | None = Field(default=None, alias="QDRANT_API_KEY")
    qdrant_collection: str = Field(default="vn_it_jobs", alias="QDRANT_COLLECTION")
    rag_rate_limit_llm_requests: int = Field(default=10, alias="RAG_RATE_LIMIT_LLM_REQUESTS")
    rag_rate_limit_light_requests: int = Field(default=30, alias="RAG_RATE_LIMIT_LIGHT_REQUESTS")
    rag_rate_limit_window_seconds: int = Field(default=60, alias="RAG_RATE_LIMIT_WINDOW_SECONDS")
    rag_daily_llm_limit: int = Field(default=200, alias="RAG_DAILY_LLM_LIMIT")
    render_env: bool = Field(default=False, alias="RENDER")
    client_ip_strategy: str = Field(default="auto", alias="CLIENT_IP_STRATEGY")
    trusted_client_ip_header: str = Field(
        default="true-client-ip", alias="TRUSTED_CLIENT_IP_HEADER"
    )
    trusted_proxy_hops: int = Field(default=3, alias="TRUSTED_PROXY_HOPS")

    @property
    def effective_client_ip_strategy(self) -> str:
        raw = self.client_ip_strategy.strip().lower()
        if raw == "auto":
            return "header" if self.render_env else "direct"
        if raw in {"direct", "header", "xff_rightmost"}:
            return raw
        return "direct"

    @property
    def postgres_dsn(self) -> str:
        if self.database_url and self.database_url.strip():
            raw_url = self.database_url.strip()
            parsed = urlparse(raw_url)
            query = parse_qs(parsed.query)
            if "sslmode" not in query and self.postgres_sslmode:
                sep = "&" if parsed.query else "?"
                return f"{raw_url}{sep}sslmode={self.postgres_sslmode}"
            return raw_url

        return (
            f"host={self.postgres_host} port={self.postgres_port} "
            f"dbname={self.postgres_db} user={self.postgres_user} "
            f"password={self.postgres_password} sslmode={self.postgres_sslmode}"
        )


def load_yaml_config(filename: str) -> dict[str, Any]:
    path = CONFIG_DIR / filename
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Expected YAML mapping in {path}")
    return data
