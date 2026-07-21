"""Tool: query_metrics. Lets an agent inspect time-series metrics and get summary statistics."""
from __future__ import annotations

import statistics
from typing import Any, Dict

from app.core.exceptions import ToolExecutionError
from app.ingestion.store import ObservabilityStore

TOOL_SCHEMA: Dict[str, Any] = {
    "name": "query_metrics",
    "description": (
        "Query a time-series metric (e.g. 'latency_ms', 'error_rate', 'cpu_percent') for a "
        "service and get summary statistics (min, max, mean, p95, last value) over the window. "
        "Use this to confirm whether an anomaly is actually present in the data before citing it "
        "as evidence."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "service": {"type": "string", "description": "Service name, e.g. 'checkout-api'."},
            "metric_name": {"type": "string", "description": "Metric to query, e.g. 'latency_ms', 'error_rate', 'cpu_percent'."},
            "since_seconds": {"type": "integer", "description": "How far back to look, in seconds.", "default": 900},
        },
        "required": ["metric_name"],
    },
}


def execute(store: ObservabilityStore, arguments: Dict[str, Any]) -> Dict[str, Any]:
    try:
        points = store.query_metrics(
            service=arguments.get("service"),
            metric_name=arguments["metric_name"],
            since_seconds=arguments.get("since_seconds", 900),
        )
    except Exception as exc:  # noqa: BLE001
        raise ToolExecutionError("query_metrics", str(exc)) from exc

    if not points:
        return {"count": 0, "message": "No data points found for the given metric/window."}

    values = [p.value for p in points]
    sorted_values = sorted(values)
    p95_index = max(0, int(len(sorted_values) * 0.95) - 1)

    return {
        "count": len(values),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
        "mean": round(statistics.fmean(values), 3),
        "p95": round(sorted_values[p95_index], 3),
        "last_value": round(values[-1], 3),
        "first_value": round(values[0], 3),
    }
