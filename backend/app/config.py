"""
Central application configuration.

All runtime configuration is sourced from environment variables via pydantic-settings.
No secrets are hardcoded. `.env.example` at repo root documents every required variable.
"""
from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- App ---
    app_name: str = "Argus"
    environment: str = Field(default="development")
    api_v1_prefix: str = "/api/v1"
    cors_origins: List[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    # --- LLM Provider ---
    anthropic_api_key: str = Field(default="")
    orchestrator_model: str = Field(default="claude-sonnet-4-6")
    skeptic_model: str = Field(default="claude-sonnet-4-6")
    triage_model: str = Field(default="claude-haiku-4-5-20251001")  # cheap model for cheap steps
    max_tokens_per_call: int = Field(default=2048)

    # --- Agent Guardrails ---
    max_investigation_steps: int = Field(default=12)
    max_tool_calls_per_agent: int = Field(default=6)
    max_investigation_cost_usd: float = Field(default=0.75)
    agent_call_timeout_seconds: int = Field(default=45)
    max_parallel_investigations: int = Field(default=5)

    # --- Database ---
    database_url: str = Field(default="postgresql+psycopg://argus:argus@postgres:5432/argus")

    # --- Redis (queue + cache) ---
    redis_url: str = Field(default="redis://redis:6379/0")

    # --- Observability backends ---
    prometheus_pushgateway_url: str = Field(default="http://prometheus:9090")
    loki_url: str = Field(default="http://loki:3100")

    # --- Sandbox app (fault-injectable demo service) ---
    sandbox_app_url: str = Field(default="http://sandbox-app:8090")

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
