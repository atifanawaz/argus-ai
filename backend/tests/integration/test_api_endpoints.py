"""
Integration tests for the Module 2 API surface.

These exercise the real FastAPI app, real SQLAlchemy models, and the real
`InvestigationService` background-task flow — the only thing stubbed out is
the LLM-calling orchestrator itself (`fake_orchestrator` in conftest.py),
because these tests must run in CI without network access or a real
Anthropic API key.
"""
from __future__ import annotations

import time

import pytest


def _poll_until_terminal(client, investigation_id: str, timeout_seconds: float = 5.0) -> dict:
    deadline = time.time() + timeout_seconds
    terminal_statuses = {"reported", "aborted_guardrail", "failed"}
    last_body = {}
    while time.time() < deadline:
        response = client.get(f"/api/v1/investigations/{investigation_id}")
        assert response.status_code == 200
        last_body = response.json()
        if last_body["status"] in terminal_statuses:
            return last_body
        time.sleep(0.1)
    raise AssertionError(f"Investigation did not reach a terminal state within {timeout_seconds}s: {last_body}")


class TestHealth:
    def test_liveness(self, client):
        response = client.get("/api/v1/health/live")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    def test_readiness_with_working_db(self, client):
        response = client.get("/api/v1/health/ready")
        assert response.status_code == 200
        assert response.json()["database"] == "reachable"


class TestIncidentCreation:
    def test_create_incident_returns_investigation_id(self, client):
        response = client.post("/api/v1/incidents", json={
            "title": "Checkout API latency spike",
            "description": "checkout-api p95 latency spiked to 4200ms starting at 14:02 UTC",
            "source": "manual",
            "severity": "high",
        })
        assert response.status_code == 201
        body = response.json()
        assert body["title"] == "Checkout API latency spike"
        assert "investigation_id" in body
        assert body["severity"] == "high"

    def test_create_incident_rejects_short_description(self, client):
        response = client.post("/api/v1/incidents", json={
            "title": "Too short", "description": "short", "source": "manual", "severity": "low",
        })
        assert response.status_code == 422

    def test_get_nonexistent_incident_returns_404(self, client):
        response = client.get("/api/v1/incidents/00000000-0000-0000-0000-000000000000")
        assert response.status_code == 404

    def test_list_incidents_includes_created_incident(self, client):
        client.post("/api/v1/incidents", json={
            "title": "Payments service errors",
            "description": "payments-service error_rate jumped from 0.1% to 12% at 09:15 UTC",
            "source": "sandbox", "severity": "critical",
        })
        response = client.get("/api/v1/incidents")
        assert response.status_code == 200
        titles = [incident["title"] for incident in response.json()]
        assert "Payments service errors" in titles


class TestInvestigationLifecycle:
    def test_investigation_reaches_reported_state_with_full_report(self, client):
        create_response = client.post("/api/v1/incidents", json={
            "title": "Checkout API latency spike",
            "description": "checkout-api p95 latency spiked to 4200ms starting at 14:02 UTC",
            "source": "manual", "severity": "high",
        })
        investigation_id = create_response.json()["investigation_id"]

        final = _poll_until_terminal(client, investigation_id)

        assert final["status"] == "reported"
        assert final["skeptic_verdict"] == "SUPPORTED"
        assert final["root_cause_report"]["confidence"] == pytest.approx(0.82)
        assert "connection pool exhaustion" in final["root_cause_report"]["root_cause_summary"]
        assert len(final["steps"]) == 3
        assert final["steps"][0]["agent_name"] == "log_agent"
        assert final["guardrail_snapshot"]["total_cost_usd"] == pytest.approx(0.02)

    def test_get_nonexistent_investigation_returns_404(self, client):
        response = client.get("/api/v1/investigations/00000000-0000-0000-0000-000000000000")
        assert response.status_code == 404

    def test_list_investigations_for_incident(self, client):
        create_response = client.post("/api/v1/incidents", json={
            "title": "Auth service 500s",
            "description": "auth-service is returning HTTP 500 on 40% of login requests since 11:00 UTC",
            "source": "manual", "severity": "critical",
        })
        incident_id = create_response.json()["id"]
        investigation_id = create_response.json()["investigation_id"]
        _poll_until_terminal(client, investigation_id)

        response = client.get(f"/api/v1/investigations/by-incident/{incident_id}")
        assert response.status_code == 200
        investigations = response.json()
        assert len(investigations) == 1
        assert investigations[0]["id"] == investigation_id


class TestIngestion:
    def test_ingest_log_accepted(self, client):
        response = client.post("/api/v1/ingest/logs", json={
            "service": "checkout-api", "level": "ERROR", "message": "Database connection timeout after 5000ms",
        })
        assert response.status_code == 202
        assert response.json() == {"accepted": True}

    def test_ingest_metric_accepted(self, client):
        response = client.post("/api/v1/ingest/metrics", json={
            "service": "checkout-api", "metric_name": "latency_ms", "value": 4200.0,
        })
        assert response.status_code == 202

    def test_ingest_trace_accepted(self, client):
        response = client.post("/api/v1/ingest/traces", json={
            "trace_id": "trace-abc123", "span_id": "span-001", "service": "checkout-api",
            "operation": "db.query", "duration_ms": 4800.0, "status": "error",
        })
        assert response.status_code == 202

    def test_ingest_log_rejects_invalid_level(self, client):
        response = client.post("/api/v1/ingest/logs", json={
            "service": "checkout-api", "level": "NOT_A_LEVEL", "message": "test",
        })
        assert response.status_code == 422


class TestWebSocketStreaming:
    def test_websocket_streams_events_to_completion(self, client):
        create_response = client.post("/api/v1/incidents", json={
            "title": "Cache layer degradation",
            "description": "redis-cache hit rate dropped from 95% to 20% starting at 16:40 UTC",
            "source": "manual", "severity": "medium",
        })
        investigation_id = create_response.json()["investigation_id"]

        received_event_types = []
        with client.websocket_connect(f"/api/v1/ws/investigations/{investigation_id}") as websocket:
            while True:
                message = websocket.receive_json()
                if message["event_type"] == "keepalive":
                    continue
                received_event_types.append(message["event_type"])
                if message["event_type"] in {"investigation.completed", "investigation.aborted", "investigation.failed"}:
                    break

        assert "investigation.started" in received_event_types
        assert received_event_types.count("investigation.step") == 3
        assert received_event_types[-1] == "investigation.completed"

    def test_websocket_replays_already_completed_investigation(self, client):
        create_response = client.post("/api/v1/incidents", json={
            "title": "Order queue backlog",
            "description": "order-processing-queue depth grew to 50000 messages starting at 08:00 UTC",
            "source": "manual", "severity": "high",
        })
        investigation_id = create_response.json()["investigation_id"]
        _poll_until_terminal(client, investigation_id)

        with client.websocket_connect(f"/api/v1/ws/investigations/{investigation_id}") as websocket:
            first_message = websocket.receive_json()
            assert first_message["event_type"] == "investigation.replay_start"

    def test_websocket_returns_error_for_unknown_investigation(self, client):
        with client.websocket_connect(
            "/api/v1/ws/investigations/00000000-0000-0000-0000-000000000000"
        ) as websocket:
            message = websocket.receive_json()
            assert message["event_type"] == "error"
            assert "not found" in message["detail"].lower()
