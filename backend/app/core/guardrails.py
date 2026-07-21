"""
Guardrail system for the multi-agent investigation loop.

This is the single most important module in Argus. Autonomous agent loops
fail in three characteristic ways in production:

  1. Runaway cost — the agent keeps calling tools/LLMs indefinitely.
  2. Infinite loops — the agent repeats the same tool call with the same
     arguments because it didn't learn anything new from the result.
  3. Silent low-confidence output — the agent produces a "root cause" report
     even when it never actually gathered enough evidence to support one.

`GuardrailMonitor` is instantiated once per investigation and threaded
through every agent call. It is deliberately synchronous and side-effect-free
except for its own internal counters, which makes it trivial to unit test in
isolation from any LLM.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List

from app.core.exceptions import GuardrailViolation


@dataclass
class ToolCallRecord:
    tool_name: str
    arguments: Dict[str, Any]
    signature: str
    timestamp: float


@dataclass
class GuardrailMonitor:
    """Tracks and enforces budgets for a single investigation.

    Parameters mirror `Settings` but are passed explicitly rather than
    imported, so this class has zero framework/config coupling and can be
    unit tested with plain numbers.
    """

    max_steps: int
    max_tool_calls_per_agent: int
    max_cost_usd: float
    max_repeat_tool_calls: int = 2

    steps_taken: int = 0
    total_cost_usd: float = 0.0
    tool_calls_by_agent: Dict[str, List[ToolCallRecord]] = field(default_factory=dict)
    start_time: float = field(default_factory=time.time)

    # ---- step / cost budgets -------------------------------------------------

    def register_step(self) -> None:
        self.steps_taken += 1
        if self.steps_taken > self.max_steps:
            raise GuardrailViolation(
                reason="Investigation exceeded maximum reasoning steps without converging.",
                budget_name="max_steps",
                limit=self.max_steps,
                observed=self.steps_taken,
            )

    def register_cost(self, cost_usd: float) -> None:
        self.total_cost_usd += cost_usd
        if self.total_cost_usd > self.max_cost_usd:
            raise GuardrailViolation(
                reason="Investigation exceeded maximum LLM spend budget.",
                budget_name="max_cost_usd",
                limit=self.max_cost_usd,
                observed=round(self.total_cost_usd, 4),
            )

    # ---- tool-call budgets and loop detection --------------------------------

    @staticmethod
    def _signature(tool_name: str, arguments: Dict[str, Any]) -> str:
        payload = json.dumps({"tool": tool_name, "args": arguments}, sort_keys=True, default=str)
        return hashlib.sha256(payload.encode()).hexdigest()

    def register_tool_call(self, agent_name: str, tool_name: str, arguments: Dict[str, Any]) -> None:
        history = self.tool_calls_by_agent.setdefault(agent_name, [])

        if len(history) >= self.max_tool_calls_per_agent:
            raise GuardrailViolation(
                reason=f"Agent '{agent_name}' exceeded its per-agent tool-call budget.",
                budget_name="max_tool_calls_per_agent",
                limit=self.max_tool_calls_per_agent,
                observed=len(history) + 1,
            )

        signature = self._signature(tool_name, arguments)
        repeats = sum(1 for record in history if record.signature == signature)
        if repeats >= self.max_repeat_tool_calls:
            raise GuardrailViolation(
                reason=(
                    f"Agent '{agent_name}' called tool '{tool_name}' with identical arguments "
                    f"{repeats + 1} times — this indicates the agent is not incorporating new "
                    "evidence and is looping rather than reasoning."
                ),
                budget_name="max_repeat_tool_calls",
                limit=self.max_repeat_tool_calls,
                observed=repeats + 1,
            )

        history.append(ToolCallRecord(tool_name=tool_name, arguments=arguments, signature=signature, timestamp=time.time()))

    # ---- evidence-sufficiency guard ------------------------------------------

    def assert_sufficient_evidence(self, evidence_items: List[Any], min_items: int = 1) -> None:
        """Prevents the synthesizer from emitting a verdict with no supporting evidence.

        This directly targets failure mode #3 above: a confident-sounding root
        cause report that was never actually grounded in retrieved data.
        """
        if len(evidence_items) < min_items:
            raise GuardrailViolation(
                reason="Synthesizer attempted to produce a verdict without sufficient grounding evidence.",
                budget_name="min_evidence_items",
                limit=min_items,
                observed=len(evidence_items),
            )

    def elapsed_seconds(self) -> float:
        return time.time() - self.start_time

    def snapshot(self) -> Dict[str, Any]:
        """Serializable summary — persisted alongside the investigation record for audit/eval."""
        return {
            "steps_taken": self.steps_taken,
            "total_cost_usd": round(self.total_cost_usd, 4),
            "elapsed_seconds": round(self.elapsed_seconds(), 2),
            "tool_calls_by_agent": {
                agent: len(calls) for agent, calls in self.tool_calls_by_agent.items()
            },
        }
