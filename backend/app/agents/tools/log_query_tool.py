"""Tool: query_logs. Lets an agent search recent log entries by service/level."""
from __future__ import annotations

from typing import Any, Dict

from app.core.exceptions import ToolExecutionError
from app.ingestion.store import ObservabilityStore

TOOL_SCHEMA: Dict[str, Any] = {
    "name": "query_logs",
    "description": (
        "Search recent application logs. Use this to find error messages, stack traces, "
        "or warnings correlated with the incident window. Returns up to `limit` most recent "
        "matching entries."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "service": {"type": "string", "description": "Service name to filter by, e.g. 'checkout-api'. Omit to search all services."},
            "level": {"type": "string", "enum": ["INFO", "WARNING", "ERROR", "CRITICAL"], "description": "Minimum log level to filter by."},
            "since_seconds": {"type": "integer", "description": "How far back to search, in seconds.", "default": 900},
            "limit": {"type": "integer", "description": "Maximum number of entries to return.", "default": 50},
        },
        "required": [],
    },
}


def execute(store: ObservabilityStore, arguments: Dict[str, Any]) -> Dict[str, Any]:
    try:
        entries = store.query_logs(
            service=arguments.get("service"),
            level=arguments.get("level"),
            since_seconds=arguments.get("since_seconds", 900),
            limit=arguments.get("limit", 50),
        )
    except Exception as exc:  # noqa: BLE001 - convert any backend failure into a typed tool error
        raise ToolExecutionError("query_logs", str(exc)) from exc

    return {
        "count": len(entries),
        "entries": [
            {
                "timestamp": e.timestamp,
                "service": e.service,
                "level": e.level,
                "message": e.message,
                "trace_id": e.trace_id,
            }
            for e in entries
        ],
    }
