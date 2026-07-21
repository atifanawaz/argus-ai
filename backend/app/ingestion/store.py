"""
Observability data store.

For the public demo deployment, Argus uses a lightweight in-process store
fed by the sandbox app's fault injector, so the whole system runs on free
infrastructure with no managed logging/metrics backend required.

The store is written against a small interface (`ObservabilityStore`) so a
production deployment can swap in a Loki/Prometheus-backed implementation
(see `infra/docker/prometheus.yml` and `docs/ARCHITECTURE.md`) without
touching any agent or tool code — the tools only ever depend on this
interface, never on the storage mechanism.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from threading import Lock
from typing import Dict, List, Optional


@dataclass
class LogEntry:
    timestamp: float
    service: str
    level: str
    message: str
    trace_id: Optional[str] = None


@dataclass
class MetricPoint:
    timestamp: float
    service: str
    metric_name: str
    value: float


@dataclass
class TraceSpan:
    trace_id: str
    span_id: str
    service: str
    operation: str
    duration_ms: float
    status: str
    timestamp: float
    parent_span_id: Optional[str] = None


class ObservabilityStore:
    """Thread-safe in-memory store. One instance per process, capped ring buffers."""

    def __init__(self, max_items: int = 5000):
        self._lock = Lock()
        self._max_items = max_items
        self._logs: List[LogEntry] = []
        self._metrics: List[MetricPoint] = []
        self._traces: List[TraceSpan] = []

    # ---- writes (called by ingestion endpoints / sandbox app) ---------------

    def write_log(self, entry: LogEntry) -> None:
        with self._lock:
            self._logs.append(entry)
            if len(self._logs) > self._max_items:
                self._logs.pop(0)

    def write_metric(self, point: MetricPoint) -> None:
        with self._lock:
            self._metrics.append(point)
            if len(self._metrics) > self._max_items:
                self._metrics.pop(0)

    def write_trace(self, span: TraceSpan) -> None:
        with self._lock:
            self._traces.append(span)
            if len(self._traces) > self._max_items:
                self._traces.pop(0)

    # ---- reads (called by agent tools) ---------------------------------------

    def query_logs(
        self, service: Optional[str] = None, level: Optional[str] = None,
        since_seconds: float = 900, limit: int = 50,
    ) -> List[LogEntry]:
        cutoff = time.time() - since_seconds
        with self._lock:
            results = [
                e for e in self._logs
                if e.timestamp >= cutoff
                and (service is None or e.service == service)
                and (level is None or e.level == level)
            ]
        return results[-limit:]

    def query_metrics(
        self, service: Optional[str] = None, metric_name: Optional[str] = None,
        since_seconds: float = 900,
    ) -> List[MetricPoint]:
        cutoff = time.time() - since_seconds
        with self._lock:
            return [
                m for m in self._metrics
                if m.timestamp >= cutoff
                and (service is None or m.service == service)
                and (metric_name is None or m.metric_name == metric_name)
            ]

    def query_traces(
        self, service: Optional[str] = None, status: Optional[str] = None,
        since_seconds: float = 900, limit: int = 50,
    ) -> List[TraceSpan]:
        cutoff = time.time() - since_seconds
        with self._lock:
            results = [
                t for t in self._traces
                if t.timestamp >= cutoff
                and (service is None or t.service == service)
                and (status is None or t.status == status)
            ]
        return results[-limit:]

    def reset(self) -> None:
        with self._lock:
            self._logs.clear()
            self._metrics.clear()
            self._traces.clear()


_store_singleton: Optional[ObservabilityStore] = None


def get_observability_store() -> ObservabilityStore:
    global _store_singleton
    if _store_singleton is None:
        _store_singleton = ObservabilityStore()
    return _store_singleton
