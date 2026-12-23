from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ReviewMode = Literal["static_only", "single_pass", "agent", "agent_with_verifier"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_version: str = "1.2.0"
    database_url: str = "sqlite:///./sentinel.db"
    llm_provider: Literal["offline", "openai", "groq"] = "offline"
    review_mode: ReviewMode | None = None
    groq_api_key: SecretStr = SecretStr("")
    groq_api_key_fallback: SecretStr = SecretStr("")
    groq_model: str = "openai/gpt-oss-120b"
    groq_fallback_model: str = "openai/gpt-oss-20b"
    groq_enable_model_fallback: bool = True
    groq_reasoning_effort: Literal["low", "medium", "high"] = "medium"
    openai_api_key: SecretStr = SecretStr("")
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4.1-mini"
    api_key: SecretStr = SecretStr("")
    github_token: SecretStr = SecretStr("")
    github_timeout_seconds: float = Field(default=20, gt=0, le=60)
    github_context_files: int = Field(default=20, ge=0, le=100)
    evaluation_results_path: str = "evaluation-results/latest.json"
    log_level: str = "INFO"
    max_diff_bytes: int = Field(default=200_000, ge=1000, le=1_000_000)
    max_request_bytes: int = Field(default=300_000, ge=1000, le=2_000_000)
    max_files: int = Field(default=100, ge=1, le=500)
    max_file_bytes: int = Field(default=200_000, ge=1000)
    max_context_bytes: int = Field(default=80_000, ge=1000)
    max_evidence_bytes: int = Field(default=600_000, ge=10_000, le=4_000_000)
    max_tool_iterations: int = Field(default=6, ge=1, le=20)
    max_tool_calls: int = Field(default=18, ge=1, le=100)
    max_token_budget: int = Field(default=32_000, ge=1000)
    max_output_tokens: int = Field(default=4096, ge=512, le=16_384)
    max_concurrent_reviews: int = Field(default=2, ge=1, le=16)
    review_queue_timeout_seconds: float = Field(default=1, gt=0, le=30)
    deterministic_preflight: bool = True
    verification_pass: bool = True
    model_batch_bytes: int = Field(default=12_000, ge=2000, le=50_000)
    environment: Literal["development", "test", "production"] = "development"
    production_evaluation_report: str = ""
    review_timeout_seconds: float = Field(default=180, gt=0)
    provider_timeout_seconds: float = Field(default=30, gt=0)
    tool_timeout_seconds: float = Field(default=15, gt=0)
    rate_limit_per_minute: int = Field(default=30, ge=1)

    @model_validator(mode="after")
    def check_provider(self):
        if self.review_mode not in {None, "static_only"} and self.llm_provider == "offline":
            raise ValueError("Model review modes require a live provider")
        if (
            self.review_mode != "static_only"
            and self.llm_provider == "openai"
            and not self.openai_api_key.get_secret_value()
        ):
            raise ValueError("OPENAI_API_KEY is required for the openai provider")
        if (
            self.review_mode != "static_only"
            and self.llm_provider == "groq"
            and not (
                self.groq_api_key.get_secret_value()
                or self.groq_api_key_fallback.get_secret_value()
            )
        ):
            raise ValueError("A Groq API key is required for the groq provider")
        if self.environment == "production":
            if self.llm_provider == "offline" or self.review_mode == "static_only":
                raise ValueError("Production AI reviews require a real LLM provider")
            if len(self.api_key.get_secret_value()) < 32:
                raise ValueError("Production API_KEY must contain at least 32 characters")
            if not self.database_url.startswith("postgresql"):
                raise ValueError("Production requires PostgreSQL")
            if not self.production_evaluation_report:
                raise ValueError("Production requires a passing live evaluation report")
        return self

    @property
    def effective_review_mode(self) -> ReviewMode:
        if self.review_mode is not None:
            return self.review_mode
        if self.llm_provider == "offline":
            return "static_only"
        return "agent_with_verifier" if self.verification_pass else "agent"

    @property
    def provider_model(self) -> str | None:
        return {"groq": self.groq_model, "openai": self.openai_model}.get(self.llm_provider)


@lru_cache
def get_settings() -> Settings:
    return Settings()
