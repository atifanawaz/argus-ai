"""Tool: query_traces. Lets an agent inspect distributed request traces."""
from __future__ import annotations

from typing import Any, Dict

from app.core.exceptions import ToolExecutionError
from app.ingestion.store import ObservabilityStore

TOOL_SCHEMA: Dict[str, Any] = {
    "name": "query_traces",
    "description": (
        "Query distributed request traces (spans) for a service, optionally filtered by status "
        "(e.g. 'error', 'ok'). Use this to see which downstream calls a failing request was "
        "making and how long each span took, to localize where in the call chain the fault "
        "originates."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "service": {"type": "string", "description": "Service name to filter spans by."},
            "status": {"type": "string", "enum": ["ok", "error"], "description": "Filter by span status."},
            "since_seconds": {"type": "integer", "default": 900},
            "limit": {"type": "integer", "default": 50},
        },
        "required": [],
    },
}


def execute(store: ObservabilityStore, arguments: Dict[str, Any]) -> Dict[str, Any]:
    try:
        spans = store.query_traces(
            service=arguments.get("service"),
            status=arguments.get("status"),
            since_seconds=arguments.get("since_seconds", 900),
            limit=arguments.get("limit", 50),
        )
    except Exception as exc:  # noqa: BLE001
        raise ToolExecutionError("query_traces", str(exc)) from exc

    return {
        "count": len(spans),
        "spans": [
            {
                "trace_id": s.trace_id,
                "span_id": s.span_id,
                "service": s.service,
                "operation": s.operation,
                "duration_ms": s.duration_ms,
                "status": s.status,
                "parent_span_id": s.parent_span_id,
            }
            for s in spans
        ],
    }
