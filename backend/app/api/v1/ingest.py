"""
Ingestion endpoints.

These are the write-side counterpart to the `query_logs` / `query_metrics` /
`query_traces` agent tools from Module 1 — they populate the same
`ObservabilityStore` those tools read from. The Module 3 sandbox
fault-injectable microservice calls these endpoints to publish synthetic
telemetry; in a production deployment this is where an OpenTelemetry
Collector exporter or a log-shipper webhook would write instead.
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.dependencies import get_store
from app.ingestion.store import LogEntry, MetricPoint, ObservabilityStore, TraceSpan

router = APIRouter(prefix="/ingest", tags=["ingestion"])


class LogIngestRequest(BaseModel):
    service: str
    level: str = Field(pattern="^(INFO|WARNING|ERROR|CRITICAL)$")
    message: str
    trace_id: str | None = None


class MetricIngestRequest(BaseModel):
    service: str
    metric_name: str
    value: float


class TraceIngestRequest(BaseModel):
    trace_id: str
    span_id: str
    service: str
    operation: str
    duration_ms: float
    status: str = Field(pattern="^(ok|error)$")
    parent_span_id: str | None = None


@router.post("/logs", status_code=202)
def ingest_log(payload: LogIngestRequest, store: ObservabilityStore = Depends(get_store)) -> dict:
    store.write_log(LogEntry(
        timestamp=time.time(), service=payload.service, level=payload.level,
        message=payload.message, trace_id=payload.trace_id,
    ))
    return {"accepted": True}


@router.post("/metrics", status_code=202)
def ingest_metric(payload: MetricIngestRequest, store: ObservabilityStore = Depends(get_store)) -> dict:
    store.write_metric(MetricPoint(
        timestamp=time.time(), service=payload.service, metric_name=payload.metric_name, value=payload.value,
    ))
    return {"accepted": True}


@router.post("/traces", status_code=202)
def ingest_trace(payload: TraceIngestRequest, store: ObservabilityStore = Depends(get_store)) -> dict:
    store.write_trace(TraceSpan(
        trace_id=payload.trace_id, span_id=payload.span_id, service=payload.service,
        operation=payload.operation, duration_ms=payload.duration_ms, status=payload.status,
        timestamp=time.time(), parent_span_id=payload.parent_span_id,
    ))
    return {"accepted": True}
