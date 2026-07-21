"""
Tool registry.

Central mapping from tool name -> (schema, executor). Agents declare which
tool *names* they're allowed to use (principle of least privilege — the log
agent cannot call query_metrics, for instance); the orchestrator resolves
names to callables through this registry rather than agents importing tool
modules directly, which keeps agent classes decoupled from tool implementations
and makes it trivial to add new tools without touching agent code.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List

from app.agents.tools import log_query_tool, metrics_query_tool, trace_query_tool
from app.core.exceptions import ToolExecutionError
from app.ingestion.store import ObservabilityStore

_EXECUTORS: Dict[str, Callable[[ObservabilityStore, Dict[str, Any]], Dict[str, Any]]] = {
    "query_logs": log_query_tool.execute,
    "query_metrics": metrics_query_tool.execute,
    "query_traces": trace_query_tool.execute,
}

_SCHEMAS: Dict[str, Dict[str, Any]] = {
    "query_logs": log_query_tool.TOOL_SCHEMA,
    "query_metrics": metrics_query_tool.TOOL_SCHEMA,
    "query_traces": trace_query_tool.TOOL_SCHEMA,
}


def get_schemas_for(tool_names: List[str]) -> List[Dict[str, Any]]:
    missing = [name for name in tool_names if name not in _SCHEMAS]
    if missing:
        raise ValueError(f"Unknown tool(s) requested: {missing}")
    return [_SCHEMAS[name] for name in tool_names]


def execute_tool(tool_name: str, store: ObservabilityStore, arguments: Dict[str, Any]) -> Dict[str, Any]:
    executor = _EXECUTORS.get(tool_name)
    if executor is None:
        raise ToolExecutionError(tool_name, "Tool is not registered.")
    return executor(store, arguments)
