from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ProviderName = Literal["mock", "openai", "anthropic", "gemini", "ollama"]
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FORGE_", env_file=".env", extra="ignore")

    database_url: str = "sqlite+pysqlite:///forge.sqlite3"
    redis_url: str = "redis://localhost:6379/0"
    secure_cookies: bool = True
    session_hours: int = Field(default=12, ge=1, le=168)
    login_attempts_per_minute: int = Field(default=10, ge=1, le=100)
    provider: ProviderName = "mock"
    llm_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = ""
    llm_timeout: float = Field(default=15, gt=0, le=30)
    llm_retries: int = Field(default=2, ge=0, le=2)
    llm_max_tokens: int = Field(default=800, ge=32, le=4096)
    input_usd_per_million: float = Field(default=0, ge=0, allow_inf_nan=False)
    output_usd_per_million: float = Field(default=0, ge=0, allow_inf_nan=False)
    fetch_urls: list[str] = Field(default_factory=list)
    form_webhook_url: str = ""
    worker_ca_file: str = ""
    retention_days: int = Field(default=90, ge=1, le=3650)
    queue_alert_seconds: int = Field(default=60, ge=5, le=86400)

    @field_validator("llm_url", "form_webhook_url")
    @classmethod
    def validate_destination(cls, value: str) -> str:
        if value:
            parsed = urlsplit(value)
            if (
                parsed.scheme not in {"https", "http"}
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError(
                    "Use a fully qualified HTTP(S) URL without credentials, query or fragment"
                )
        return value

    @model_validator(mode="after")
    def validate_provider(self) -> "Settings":
        if self.form_webhook_url and not self.form_webhook_url.startswith("https://"):
            raise ValueError("FORGE_FORM_WEBHOOK_URL must use HTTPS")
        if self.provider != "ollama" and self.llm_url and not self.llm_url.startswith("https://"):
            raise ValueError("Remote LLM endpoints must use HTTPS")
        if self.provider != "mock" and not self.llm_model:
            raise ValueError("FORGE_LLM_MODEL is required for live providers")
        if (
            self.provider in {"openai", "anthropic", "gemini"}
            and not self.llm_api_key.get_secret_value()
        ):
            raise ValueError("FORGE_LLM_API_KEY is required for the configured provider")
        return self


@lru_cache
def settings() -> Settings:
    return Settings()
