"""
Investigation orchestrator.

This is the top-level coordinator that a caller (the API layer) interacts
with. It is intentionally the only piece of code that knows about the full
pipeline shape (plan -> gather -> challenge -> synthesize); individual
agents know nothing about each other.

Design note on why the skeptic is non-optional: early prototypes of this
system that skipped the skeptic stage converged on plausible-sounding but
wrong root causes roughly as often as they were right, because the
specialist agents share the same prior (the orchestrator's initial
hypothesis) and tend to confirm rather than challenge it. Making the
skeptic's challenge a mandatory state-machine step, not a configurable
option, is a direct response to that observed failure mode.
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.agents.base import AgentResult, AgentStep
from app.agents.log_agent import LogAgent
from app.agents.metrics_agent import MetricsAgent
from app.agents.prompts.orchestrator_system import ORCHESTRATOR_SYSTEM_PROMPT
from app.agents.skeptic_agent import SkepticAgent
from app.agents.synthesizer_agent import SynthesizerAgent
from app.agents.trace_agent import TraceAgent
from app.config import get_settings
from app.core.exceptions import GuardrailViolation, LLMProviderError
from app.core.guardrails import GuardrailMonitor
from app.core.llm_client import LLMClient
from app.core.state_machine import InvestigationState, InvestigationStateMachine
from app.ingestion.store import ObservabilityStore

logger = logging.getLogger("argus.orchestrator")

_SPECIALIST_CLASSES = {"log_agent": LogAgent, "metrics_agent": MetricsAgent, "trace_agent": TraceAgent}


@dataclass
class InvestigationResult:
    investigation_id: str
    final_state: InvestigationState
    hypothesis: Optional[str] = None
    root_cause_report: Optional[Dict[str, Any]] = None
    skeptic_verdict: Optional[str] = None
    all_steps: List[AgentStep] = field(default_factory=list)
    guardrail_snapshot: Optional[Dict[str, Any]] = None
    duration_seconds: float = 0.0
    error: Optional[str] = None


class InvestigationOrchestrator:
    def __init__(self, llm_client: Optional[LLMClient] = None, store: Optional[ObservabilityStore] = None):
        settings = get_settings()
        self._llm = llm_client or LLMClient()
        self._store = store
        self._settings = settings

    async def investigate(self, incident_description: str, store: ObservabilityStore) -> InvestigationResult:
        investigation_id = str(uuid.uuid4())
        started_at = time.time()
        sm = InvestigationStateMachine()
        all_steps: List[AgentStep] = []

        guardrails = GuardrailMonitor(
            max_steps=self._settings.max_investigation_steps,
            max_tool_calls_per_agent=self._settings.max_tool_calls_per_agent,
            max_cost_usd=self._settings.max_investigation_cost_usd,
        )

        try:
            # ---- 1. PLANNING ---------------------------------------------------
            sm.transition(InvestigationState.PLANNING)
            plan = await self._plan(incident_description, guardrails)

            # ---- 2. GATHERING EVIDENCE -----------------------------------------
            sm.transition(InvestigationState.GATHERING_EVIDENCE)
            evidence_results: List[AgentResult] = []
            evidence_context = ""

            for specialist_name in plan["dispatch_order"]:
                agent_cls = _SPECIALIST_CLASSES.get(specialist_name)
                if agent_cls is None:
                    continue
                agent = agent_cls(self._llm, store)
                result = await agent.run(
                    task_description=incident_description, guardrails=guardrails, context=evidence_context,
                )
                evidence_results.append(result)
                all_steps.extend(result.steps)
                if result.stopped_by_guardrail:
                    raise GuardrailViolation(
                        reason=result.guardrail_reason or "unknown", budget_name="agent_internal",
                        limit=0, observed=0,
                    )
                evidence_context += f"\n[{specialist_name} finding]: {result.final_text}"

            # ---- 3. CHALLENGING (skeptic) ---------------------------------------
            sm.transition(InvestigationState.CHALLENGING)
            skeptic = SkepticAgent(self._llm, store)
            skeptic_task = (
                f"Incident: {incident_description}\n\nHypothesis under test: {plan['hypothesis']}\n\n"
                f"Evidence gathered so far:{evidence_context}\n\n"
                "Independently verify this hypothesis using the tools available to you."
            )
            skeptic_result = await skeptic.run(task_description=skeptic_task, guardrails=guardrails)
            all_steps.extend(skeptic_result.steps)
            if skeptic_result.stopped_by_guardrail:
                raise GuardrailViolation(
                    reason=skeptic_result.guardrail_reason or "unknown", budget_name="agent_internal", limit=0, observed=0,
                )
            verdict = _extract_verdict(skeptic_result.final_text)

            # ---- 4. SYNTHESIZING --------------------------------------------------
            sm.transition(InvestigationState.SYNTHESIZING)
            guardrails.assert_sufficient_evidence(evidence_results, min_items=1)

            synthesizer = SynthesizerAgent(self._llm, store)
            synth_task = (
                f"Incident: {incident_description}\n\nOriginal hypothesis: {plan['hypothesis']}\n\n"
                f"Evidence:{evidence_context}\n\nSkeptic's full analysis:\n{skeptic_result.final_text}"
            )
            synth_result = await synthesizer.run(task_description=synth_task, guardrails=guardrails)
            all_steps.extend(synth_result.steps)
            report = _parse_json_block(synth_result.final_text)

            sm.transition(InvestigationState.REPORTED)

            return InvestigationResult(
                investigation_id=investigation_id, final_state=sm.state, hypothesis=plan["hypothesis"],
                root_cause_report=report, skeptic_verdict=verdict, all_steps=all_steps,
                guardrail_snapshot=guardrails.snapshot(), duration_seconds=round(time.time() - started_at, 2),
            )

        except GuardrailViolation as violation:
            sm.transition(InvestigationState.ABORTED_GUARDRAIL)
            logger.warning("Investigation %s aborted by guardrail: %s", investigation_id, violation)
            return InvestigationResult(
                investigation_id=investigation_id, final_state=sm.state, all_steps=all_steps,
                guardrail_snapshot=guardrails.snapshot(), duration_seconds=round(time.time() - started_at, 2),
                error=str(violation),
            )
        except LLMProviderError as exc:
            sm.transition(InvestigationState.FAILED)
            logger.error("Investigation %s failed: %s", investigation_id, exc)
            return InvestigationResult(
                investigation_id=investigation_id, final_state=sm.state, all_steps=all_steps,
                guardrail_snapshot=guardrails.snapshot(), duration_seconds=round(time.time() - started_at, 2),
                error=str(exc),
            )

    async def _plan(self, incident_description: str, guardrails: GuardrailMonitor) -> Dict[str, Any]:
        guardrails.register_step()
        response = await self._llm.call(
            model=self._settings.orchestrator_model,
            system=ORCHESTRATOR_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": f"Incident signal: {incident_description}"}],
        )
        guardrails.register_cost(response.cost_usd)
        plan = _parse_json_block(response.text)

        valid_agents = set(_SPECIALIST_CLASSES.keys())
        plan["dispatch_order"] = [a for a in plan.get("dispatch_order", []) if a in valid_agents] or list(valid_agents)
        plan.setdefault("hypothesis", "Unspecified — orchestrator did not produce a hypothesis.")
        return plan


def _parse_json_block(text: str) -> Dict[str, Any]:
    """Extracts a JSON object from model output, tolerant of surrounding markdown fences."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1:
        return {"raw_text": text}
    try:
        return json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError:
        return {"raw_text": text}


def _extract_verdict(skeptic_text: str) -> str:
    for line in skeptic_text.splitlines():
        if line.strip().upper().startswith("VERDICT:"):
            return line.split(":", 1)[1].strip()
    return "UNKNOWN"
