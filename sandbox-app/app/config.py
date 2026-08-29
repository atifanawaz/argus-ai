"""Sandbox app configuration."""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class SandboxSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    argus_backend_url: str = Field(default="http://backend:8000")
    ingest_prefix: str = Field(default="/api/v1/ingest")

    # How often the traffic generator emits a batch of telemetry, in seconds.
    tick_interval_seconds: float = Field(default=2.0)

    services: list[str] = Field(default_factory=lambda: ["checkout-api", "auth-service", "redis-cache"])


@lru_cache
def get_sandbox_settings() -> SandboxSettings:
    return SandboxSettings()