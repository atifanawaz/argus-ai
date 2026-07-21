"""
Base agent: implements the shared ReAct-style tool-use loop.

Every specialist agent (log, metrics, trace, skeptic) subclasses this and
supplies a system prompt, an allowed tool list, and a model. The loop itself
— call LLM, execute any requested tools, feed results back, repeat until the
model stops requesting tools or a guardrail fires — lives here exactly once,
so specialist agents are pure configuration plus prompt engineering, not
reimplementations of the loop.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.agents.tools.registry import execute_tool, get_schemas_for
from app.core.exceptions import GuardrailViolation, ToolExecutionError
from app.core.guardrails import GuardrailMonitor
from app.core.llm_client import LLMClient
from app.ingestion.store import ObservabilityStore

logger = logging.getLogger("argus.agents")


@dataclass
class AgentStep:
    """One recorded step of an agent's reasoning — persisted for the live trace UI and eval."""
    agent_name: str
    step_type: str  # "reasoning" | "tool_call" | "tool_result" | "final_output" | "guardrail_stop"
    content: str
    tool_name: Optional[str] = None
    tool_arguments: Optional[Dict[str, Any]] = None
    tool_result: Optional[Dict[str, Any]] = None


@dataclass
class AgentResult:
    agent_name: str
    final_text: str
    steps: List[AgentStep] = field(default_factory=list)
    stopped_by_guardrail: bool = False
    guardrail_reason: Optional[str] = None


class BaseAgent:
    name: str = "base_agent"
    system_prompt: str = ""
    allowed_tools: List[str] = []
    model: str = ""
    max_internal_iterations: int = 4

    def __init__(self, llm_client: LLMClient, store: ObservabilityStore):
        self._llm = llm_client
        self._store = store

    async def run(
        self,
        task_description: str,
        guardrails: GuardrailMonitor,
        context: Optional[str] = None,
    ) -> AgentResult:
        """Executes the tool-use reasoning loop for this agent's assigned task."""
        steps: List[AgentStep] = []
        messages: List[Dict[str, Any]] = [
            {
                "role": "user",
                "content": self._build_initial_prompt(task_description, context),
            }
        ]
        tool_schemas = get_schemas_for(self.allowed_tools) if self.allowed_tools else None

        for _ in range(self.max_internal_iterations):
            try:
                guardrails.register_step()
            except GuardrailViolation as violation:
                steps.append(AgentStep(agent_name=self.name, step_type="guardrail_stop", content=str(violation)))
                return AgentResult(
                    agent_name=self.name, final_text="", steps=steps,
                    stopped_by_guardrail=True, guardrail_reason=str(violation),
                )

            response = await self._llm.call(
                model=self.model, system=self.system_prompt, messages=messages, tools=tool_schemas,
            )
            guardrails.register_cost(response.cost_usd)

            if response.text:
                steps.append(AgentStep(agent_name=self.name, step_type="reasoning", content=response.text))

            if not response.tool_calls or response.stop_reason != "tool_use":
                steps.append(AgentStep(agent_name=self.name, step_type="final_output", content=response.text))
                return AgentResult(agent_name=self.name, final_text=response.text, steps=steps)

            # Model requested tool(s) — execute each, guard, and feed results back.
            messages.append({"role": "assistant", "content": self._assistant_content_blocks(response)})
            tool_result_blocks = []

            for call in response.tool_calls:
                try:
                    guardrails.register_tool_call(self.name, call["name"], call["input"])
                    result = execute_tool(call["name"], self._store, call["input"])
                    steps.append(AgentStep(
                        agent_name=self.name, step_type="tool_call", content=f"Called {call['name']}",
                        tool_name=call["name"], tool_arguments=call["input"], tool_result=result,
                    ))
                    tool_result_blocks.append({
                        "type": "tool_result", "tool_use_id": call["id"], "content": _stringify(result),
                    })
                except GuardrailViolation as violation:
                    steps.append(AgentStep(agent_name=self.name, step_type="guardrail_stop", content=str(violation)))
                    return AgentResult(
                        agent_name=self.name, final_text="", steps=steps,
                        stopped_by_guardrail=True, guardrail_reason=str(violation),
                    )
                except ToolExecutionError as exc:
                    tool_result_blocks.append({
                        "type": "tool_result", "tool_use_id": call["id"],
                        "content": f"Tool error: {exc}", "is_error": True,
                    })

            messages.append({"role": "user", "content": tool_result_blocks})

        # Exhausted internal iterations without a natural stop — return best-effort text.
        return AgentResult(agent_name=self.name, final_text="", steps=steps,
                            stopped_by_guardrail=True,
                            guardrail_reason="Agent exhausted internal iteration budget without converging.")

    @staticmethod
    def _assistant_content_blocks(response) -> List[Dict[str, Any]]:
        blocks: List[Dict[str, Any]] = []
        if response.text:
            blocks.append({"type": "text", "text": response.text})
        for call in response.tool_calls:
            blocks.append({"type": "tool_use", "id": call["id"], "name": call["name"], "input": call["input"]})
        return blocks

    def _build_initial_prompt(self, task_description: str, context: Optional[str]) -> str:
        parts = [f"Task: {task_description}"]
        if context:
            parts.append(f"\nContext from prior investigation steps:\n{context}")
        return "\n".join(parts)


def _stringify(result: Dict[str, Any]) -> str:
    import json
    return json.dumps(result, default=str)
