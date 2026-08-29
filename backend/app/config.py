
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

    # --- LLM Provider: Groq (free tier, no card required, OpenAI-compatible API, hosted) ---
    # Get a free key at https://console.groq.com/keys - no payment method needed to sign up.
    # llama-3.1-8b-instant is the default for all three roles: fastest, and the free-tier
    # rate limit headroom on it is generous relative to the larger models, which matters
    # because one investigation makes many calls (multiple agents x multiple tool-use rounds).
    # Override SKEPTIC_MODEL/ORCHESTRATOR_MODEL to a larger model (e.g. llama-3.3-70b-versatile)
    # for better reasoning quality if you're comfortable with a lower free-tier request ceiling.
    groq_api_key: str = Field(default="")
    groq_base_url: str = Field(default="https://api.groq.com/openai/v1")
    orchestrator_model: str = Field(default="llama-3.1-8b-instant")
    skeptic_model: str = Field(default="llama-3.1-8b-instant")
    triage_model: str = Field(default="llama-3.1-8b-instant")
    max_tokens_per_call: int = Field(default=700)

    # --- Agent Guardrails ---
    max_investigation_steps: int = Field(default=20)
    max_tool_calls_per_agent: int = Field(default=6)
    max_investigation_cost_usd: float = Field(default=0.75)  # inert on the free tier - cost is always $0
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
