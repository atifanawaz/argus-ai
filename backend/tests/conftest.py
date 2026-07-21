"""
Shared pytest fixtures for the integration test suite.

Uses an in-memory SQLite database per test (via `StaticPool` so the single
in-memory connection is shared across the whole test rather than being
recreated per connection) so the suite runs in CI with zero external
dependencies — no Postgres container required. Production always runs
against real PostgreSQL; this is a test-only substitution enabled by the
portable `GUID` type in `app/db/types.py`.
"""
from __future__ import annotations

import asyncio
from typing import Generator
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.agents.orchestrator import InvestigationOrchestrator, InvestigationResult
from app.core.state_machine import InvestigationState
from app.db.session import Base, get_db
from app.dependencies import get_orchestrator, get_session_factory, get_store
from app.ingestion.store import ObservabilityStore
from app.main import app
from app.models import agent_trace, incident, investigation  # noqa: F401


@pytest.fixture()
def test_engine():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def test_session_factory(test_engine):
    return sessionmaker(bind=test_engine, autoflush=False, autocommit=False, future=True)


@pytest.fixture()
def fake_orchestrator() -> InvestigationOrchestrator:
    """A stubbed orchestrator that returns a deterministic, realistic result without calling
    the real Anthropic API — API integration tests must not depend on network access or
    burn real LLM spend."""
    orchestrator = AsyncMock(spec=InvestigationOrchestrator)

    async def _fake_investigate(incident_description: str, store: ObservabilityStore) -> InvestigationResult:
        from app.agents.base import AgentStep

        return InvestigationResult(
            investigation_id="fake",
            final_state=InvestigationState.REPORTED,
            hypothesis="checkout-api is failing due to a downstream database timeout.",
            root_cause_report={
                "root_cause_summary": "Database connection pool exhaustion on checkout-api.",
                "confidence": 0.82,
                "evidence_citations": ["query_metrics: p95 latency 4200ms", "query_logs: DB timeout errors"],
                "recommended_remediation": "Increase connection pool size and add circuit breaker.",
                "caveats": "",
            },
            skeptic_verdict="SUPPORTED",
            all_steps=[
                AgentStep(agent_name="log_agent", step_type="tool_call", content="Called query_logs",
                          tool_name="query_logs", tool_arguments={"service": "checkout-api"},
                          tool_result={"count": 1, "entries": []}),
                AgentStep(agent_name="log_agent", step_type="final_output",
                          content="Logs show repeated DB timeout errors on checkout-api."),
                AgentStep(agent_name="synthesizer_agent", step_type="final_output",
                          content="Root cause: database connection pool exhaustion."),
            ],
            guardrail_snapshot={"steps_taken": 3, "total_cost_usd": 0.02, "elapsed_seconds": 1.1, "tool_calls_by_agent": {"log_agent": 1}},
            duration_seconds=1.1,
        )

    orchestrator.investigate = AsyncMock(side_effect=_fake_investigate)
    return orchestrator


@pytest.fixture()
def client(test_session_factory, fake_orchestrator) -> Generator[TestClient, None, None]:
    def _override_get_db():
        db = test_session_factory()
        try:
            yield db
        finally:
            db.close()

    def _override_get_orchestrator():
        return fake_orchestrator

    def _override_get_store():
        return ObservabilityStore()

    def _override_get_session_factory():
        return test_session_factory

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_orchestrator] = _override_get_orchestrator
    app.dependency_overrides[get_store] = _override_get_store
    app.dependency_overrides[get_session_factory] = _override_get_session_factory

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
