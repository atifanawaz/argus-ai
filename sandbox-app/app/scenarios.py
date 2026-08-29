"""
Golden fault scenario definitions.

Each `Scenario` describes one realistic production failure mode: what
"healthy" telemetry looks like for the affected service, what telemetry
looks like while the fault is active, and the `expected_root_cause` string —
the ground truth that Module 5's evaluation harness will use to grade
whether Argus actually finds the right answer, not just *an* answer.

Keeping scenario definitions here, decoupled from the traffic generator that
consumes them, means adding a new fault type is a pure data change — no
change to `traffic_generator.py` or `telemetry_client.py` is required.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Callable, List, Tuple

LogTuple = Tuple[str, str, str]          # (service, level, message)
MetricTuple = Tuple[str, str, float]     # (service, metric_name, value)
TraceTuple = Tuple[str, str, float, str] # (service, operation, duration_ms, status)


@dataclass(frozen=True)
class Scenario:
    name: str
    display_name: str
    affected_service: str
    description: str
    expected_root_cause: str
    healthy_fn: Callable[[], Tuple[List[LogTuple], List[MetricTuple], List[TraceTuple]]] = field(repr=False)
    faulty_fn: Callable[[], Tuple[List[LogTuple], List[MetricTuple], List[TraceTuple]]] = field(repr=False)

    def healthy_tick(self):
        return self.healthy_fn()

    def faulty_tick(self):
        return self.faulty_fn()


def _db_pool_exhaustion_healthy():
    logs = [("checkout-api", "INFO", "Order processed successfully.")]
    metrics = [
        ("checkout-api", "latency_ms", random.uniform(120, 260)),
        ("checkout-api", "error_rate", random.uniform(0.0, 0.5)),
    ]
    traces = [("checkout-api", "db.query", random.uniform(15, 60), "ok")]
    return logs, metrics, traces


def _db_pool_exhaustion_faulty():
    logs = [
        ("checkout-api", "ERROR", "Database connection timeout after 5000ms."),
        ("checkout-api", "ERROR", "Connection pool exhausted: 0 of 20 connections available."),
    ]
    metrics = [
        ("checkout-api", "latency_ms", random.uniform(3800, 4600)),
        ("checkout-api", "error_rate", random.uniform(35, 55)),
    ]
    traces = [("checkout-api", "db.query", random.uniform(4500, 5200), "error")]
    return logs, metrics, traces


DB_CONNECTION_POOL_EXHAUSTION = Scenario(
    name="db_connection_pool_exhaustion",
    display_name="Database Connection Pool Exhaustion",
    affected_service="checkout-api",
    description="checkout-api's database connection pool is fully exhausted, causing requests to queue and time out.",
    expected_root_cause="Database connection pool exhaustion on checkout-api causing request timeouts.",
    healthy_fn=_db_pool_exhaustion_healthy,
    faulty_fn=_db_pool_exhaustion_faulty,
)


def _cache_collapse_healthy():
    logs = [("redis-cache", "INFO", "Cache hit.")]
    metrics = [
        ("redis-cache", "cache_hit_rate_percent", random.uniform(90, 98)),
        ("redis-cache", "latency_ms", random.uniform(2, 8)),
    ]
    traces = [("redis-cache", "cache.get", random.uniform(1, 5), "ok")]
    return logs, metrics, traces


def _cache_collapse_faulty():
    logs = [
        ("redis-cache", "WARNING", "Cache miss rate elevated — falling back to primary datastore."),
        ("redis-cache", "ERROR", "Eviction storm detected: memory limit reached, evicting active keys."),
    ]
    metrics = [
        ("redis-cache", "cache_hit_rate_percent", random.uniform(10, 25)),
        ("redis-cache", "latency_ms", random.uniform(180, 320)),
    ]
    traces = [("redis-cache", "cache.get", random.uniform(150, 300), "error")]
    return logs, metrics, traces


CACHE_HIT_RATE_COLLAPSE = Scenario(
    name="cache_hit_rate_collapse",
    display_name="Cache Hit Rate Collapse",
    affected_service="redis-cache",
    description="redis-cache is hitting its memory limit and evicting active keys, collapsing the hit rate.",
    expected_root_cause="redis-cache memory limit reached, triggering an eviction storm and hit-rate collapse.",
    healthy_fn=_cache_collapse_healthy,
    faulty_fn=_cache_collapse_faulty,
)


def _auth_error_spike_healthy():
    logs = [("auth-service", "INFO", "Login successful.")]
    metrics = [
        ("auth-service", "error_rate", random.uniform(0.0, 1.0)),
        ("auth-service", "latency_ms", random.uniform(40, 100)),
    ]
    traces = [("auth-service", "auth.login", random.uniform(30, 90), "ok")]
    return logs, metrics, traces


def _auth_error_spike_faulty():
    logs = [
        ("auth-service", "ERROR", "Unhandled exception in login handler: JWT signing key not found."),
        ("auth-service", "CRITICAL", "Key rotation left auth-service without a valid signing key."),
    ]
    metrics = [
        ("auth-service", "error_rate", random.uniform(38, 60)),
        ("auth-service", "latency_ms", random.uniform(80, 150)),
    ]
    traces = [("auth-service", "auth.login", random.uniform(60, 140), "error")]
    return logs, metrics, traces


AUTH_SERVICE_ERROR_SPIKE = Scenario(
    name="auth_service_error_spike",
    display_name="Auth Service Signing Key Failure",
    affected_service="auth-service",
    description="A key rotation removed the active JWT signing key, causing auth-service login to fail service-wide.",
    expected_root_cause="Missing JWT signing key on auth-service after a key rotation, causing widespread login failures.",
    healthy_fn=_auth_error_spike_healthy,
    faulty_fn=_auth_error_spike_faulty,
)


ALL_SCENARIOS: dict[str, Scenario] = {
    s.name: s for s in [DB_CONNECTION_POOL_EXHAUSTION, CACHE_HIT_RATE_COLLAPSE, AUTH_SERVICE_ERROR_SPIKE]
}


def get_scenario(name: str) -> Scenario | None:
    return ALL_SCENARIOS.get(name)


def list_scenarios() -> List[Scenario]:
    return list(ALL_SCENARIOS.values())