"""Centralized configuration for Smart LLM Gateway.

All runtime settings, the allowed model catalog, and model pricing estimates
live in this single module so they are easy to inspect and update.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


@dataclass(frozen=True)
class ModelConfig:
    """Metadata and estimated pricing for a single supported LLM model.

    Prices are USD per 1,000,000 tokens and are **estimates only**.
    Provider pricing changes over time — update MODEL_CATALOG whenever
    upstream vendors adjust their rates.
    """

    model_id: str
    provider: str
    display_name: str
    api_key_env: str
    input_cost_per_1m_tokens: Optional[float]
    output_cost_per_1m_tokens: Optional[float]
    description: str


# Central source of truth for allowed models and estimated pricing.
# LiteLLM uses the exact `model_id` string (e.g., "gemini/gemini-2.0-flash").
MODEL_CATALOG: Dict[str, ModelConfig] = {
    "gpt-4o-mini": ModelConfig(
        model_id="gpt-4o-mini",
        provider="openai",
        display_name="GPT-4o mini",
        api_key_env="OPENAI_API_KEY",
        input_cost_per_1m_tokens=0.15,
        output_cost_per_1m_tokens=0.60,
        description="Fast, low-cost OpenAI model suitable for general chat and coding.",
    ),
    "gpt-4o": ModelConfig(
        model_id="gpt-4o",
        provider="openai",
        display_name="GPT-4o",
        api_key_env="OPENAI_API_KEY",
        input_cost_per_1m_tokens=2.50,
        output_cost_per_1m_tokens=10.00,
        description="Higher-capability OpenAI model for complex reasoning tasks.",
    ),
    "gemini/gemini-2.0-flash": ModelConfig(
        model_id="gemini/gemini-2.0-flash",
        provider="gemini",
        display_name="Gemini 2.0 Flash",
        api_key_env="GEMINI_API_KEY",
        input_cost_per_1m_tokens=0.10,
        output_cost_per_1m_tokens=0.40,
        description="Fast, low-cost Google Gemini model great for general tasks and fallback.",
    ),
    "gemini/gemini-2.5-pro": ModelConfig(
        model_id="gemini/gemini-2.5-pro",
        provider="gemini",
        display_name="Gemini 2.5 Pro",
        api_key_env="GEMINI_API_KEY",
        input_cost_per_1m_tokens=1.25,
        output_cost_per_1m_tokens=10.00,
        description="Capable Google Gemini model for multi-step reasoning and coding.",
    ),
}


class Settings(BaseSettings):
    """Application settings loaded from environment variables or a local `.env`."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App metadata
    app_name: str = "Smart LLM Gateway"
    app_version: str = "0.1.0"
    environment: str = "development"
    log_level: str = "INFO"

    # Authentication (single-tenant MVP)
    gateway_api_key: str = Field(default="dev-gateway-key", alias="GATEWAY_API_KEY")
    admin_api_key: str = Field(default="dev-admin-key", alias="ADMIN_API_KEY")

    # Provider credentials (optional at startup; required when calling that provider)
    openai_api_key: Optional[str] = Field(default=None, alias="OPENAI_API_KEY")
    gemini_api_key: Optional[str] = Field(default=None, alias="GEMINI_API_KEY")

    # Routing & models (all category models are overridable via env vars)
    primary_model: str = Field(default="gpt-4o-mini", alias="PRIMARY_MODEL")
    fallback_model: str = Field(default="gemini/gemini-2.0-flash", alias="FALLBACK_MODEL")
    general_model: str = Field(default="gpt-4o-mini", alias="GENERAL_MODEL")
    coding_model: str = Field(default="gemini/gemini-2.0-flash", alias="CODING_MODEL")
    reasoning_model: str = Field(default="gpt-4o", alias="REASONING_MODEL")

    # Infrastructure
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    database_url: str = Field(
        default="sqlite:///./smart_llm_gateway.db",
        alias="DATABASE_URL",
    )

    # Semantic caching
    cache_enabled: bool = Field(default=True, alias="CACHE_ENABLED")
    cache_ttl_seconds: int = Field(default=3600, alias="CACHE_TTL_SECONDS", ge=1)
    cache_similarity_threshold: float = Field(
        default=0.85,
        alias="CACHE_SIMILARITY_THRESHOLD",
        ge=0.0,
        le=1.0,
    )
    embedding_provider: str = Field(
        default="sentence-transformers",
        alias="EMBEDDING_PROVIDER",
    )
    embedding_model: str = Field(default="all-MiniLM-L6-v2", alias="EMBEDDING_MODEL")
    cache_max_entries: int = Field(default=500, alias="CACHE_MAX_ENTRIES", ge=10)

    # Rate limiting
    rate_limit_per_minute: int = Field(default=30, alias="RATE_LIMIT_PER_MINUTE", ge=1)

    # Reliability
    request_timeout_seconds: float = Field(
        default=30.0,
        alias="REQUEST_TIMEOUT_SECONDS",
        gt=0.0,
    )
    max_retries: int = Field(default=2, alias="MAX_RETRIES", ge=0, le=5)
    retry_base_delay_seconds: float = Field(
        default=0.5,
        alias="RETRY_BASE_DELAY_SECONDS",
        ge=0.0,
    )
    retry_max_delay_seconds: float = Field(
        default=4.0,
        alias="RETRY_MAX_DELAY_SECONDS",
        ge=0.0,
    )

    # CORS
    cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        alias="CORS_ORIGINS",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def is_provider_configured(self, provider: str) -> bool:
        """Return True when the API key for the given provider is non-empty."""
        if provider == "openai":
            return bool(self.openai_api_key and self.openai_api_key.strip())
        if provider == "gemini":
            return bool(self.gemini_api_key and self.gemini_api_key.strip())
        return False

    def get_model_config(self, model_id: str) -> Optional[ModelConfig]:
        """Look up model metadata and pricing from the central catalog."""
        return MODEL_CATALOG.get(model_id)

    def allowed_models(self) -> List[ModelConfig]:
        """Return all configured models in the allowlist."""
        return list(MODEL_CATALOG.values())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance for the running process."""
    return Settings()
