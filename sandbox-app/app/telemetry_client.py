"""
Telemetry client.

Thin wrapper around `httpx.AsyncClient` that posts the log/metric/trace
tuples produced by a scenario tick to the backend's `/api/v1/ingest/*`
endpoints (see Module 2's `app/api/v1/ingest.py`). Kept separate from
`traffic_generator.py` so the generator's tick logic can be tested without
any real HTTP calls, by injecting a fake client with the same interface.
"""
from __future__ import annotations

import logging
import uuid
from typing import List

import httpx

from app.config import SandboxSettings
from app.scenarios import LogTuple, MetricTuple, TraceTuple

logger = logging.getLogger("sandbox.telemetry_client")


class TelemetryClient:
    def __init__(self, settings: SandboxSettings, client: httpx.AsyncClient | None = None):
        self._settings = settings
        self._client = client or httpx.AsyncClient(base_url=settings.argus_backend_url, timeout=5.0)
        self._owns_client = client is None

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def send_logs(self, logs: List[LogTuple]) -> None:
        for service, level, message in logs:
            await self._post("/logs", {"service": service, "level": level, "message": message})

    async def send_metrics(self, metrics: List[MetricTuple]) -> None:
        for service, metric_name, value in metrics:
            await self._post("/metrics", {"service": service, "metric_name": metric_name, "value": value})

    async def send_traces(self, traces: List[TraceTuple]) -> None:
        trace_id = uuid.uuid4().hex
        for service, operation, duration_ms, status in traces:
            await self._post("/traces", {
                "trace_id": trace_id, "span_id": uuid.uuid4().hex[:16], "service": service,
                "operation": operation, "duration_ms": duration_ms, "status": status,
            })

    async def _post(self, path: str, payload: dict) -> None:
        url = f"{self._settings.ingest_prefix}{path}"
        try:
            response = await self._client.post(url, json=payload)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            # Telemetry delivery is best-effort — a dropped ingest call should never crash
            # the traffic generator loop; it just means this tick's data point is missing.
            logger.warning("Failed to post telemetry to %s: %s", url, exc)