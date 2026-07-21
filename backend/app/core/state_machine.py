"""
Investigation state machine.

Every investigation moves through a fixed set of states in a fixed order.
Enforcing this explicitly (rather than letting the orchestrator set an
arbitrary status string) means illegal transitions — e.g. jumping straight
to REPORTED without ever running the skeptic — are caught at the type level,
which matters a great deal once this loop is triggered automatically by
production alerts rather than a human clicking a button.
"""
from __future__ import annotations

from enum import Enum
from typing import Dict, Set

from app.core.exceptions import InvalidStateTransition


class InvestigationState(str, Enum):
    PENDING = "pending"
    PLANNING = "planning"
    GATHERING_EVIDENCE = "gathering_evidence"
    CHALLENGING = "challenging"
    SYNTHESIZING = "synthesizing"
    REPORTED = "reported"
    ABORTED_GUARDRAIL = "aborted_guardrail"
    FAILED = "failed"


_ALLOWED_TRANSITIONS: Dict[InvestigationState, Set[InvestigationState]] = {
    InvestigationState.PENDING: {InvestigationState.PLANNING, InvestigationState.FAILED},
    InvestigationState.PLANNING: {
        InvestigationState.GATHERING_EVIDENCE, InvestigationState.ABORTED_GUARDRAIL, InvestigationState.FAILED,
    },
    InvestigationState.GATHERING_EVIDENCE: {
        InvestigationState.CHALLENGING, InvestigationState.ABORTED_GUARDRAIL, InvestigationState.FAILED,
    },
    InvestigationState.CHALLENGING: {
        InvestigationState.SYNTHESIZING, InvestigationState.ABORTED_GUARDRAIL, InvestigationState.FAILED,
    },
    InvestigationState.SYNTHESIZING: {
        InvestigationState.REPORTED, InvestigationState.ABORTED_GUARDRAIL, InvestigationState.FAILED,
    },
    InvestigationState.REPORTED: set(),
    InvestigationState.ABORTED_GUARDRAIL: set(),
    InvestigationState.FAILED: set(),
}


class InvestigationStateMachine:
    def __init__(self, initial: InvestigationState = InvestigationState.PENDING):
        self._state = initial
        self._history = [initial]

    @property
    def state(self) -> InvestigationState:
        return self._state

    @property
    def history(self) -> list:
        return list(self._history)

    def transition(self, target: InvestigationState) -> None:
        allowed = _ALLOWED_TRANSITIONS.get(self._state, set())
        if target not in allowed:
            raise InvalidStateTransition(current_state=self._state.value, attempted_state=target.value)
        self._state = target
        self._history.append(target)

    def is_terminal(self) -> bool:
        return len(_ALLOWED_TRANSITIONS.get(self._state, set())) == 0
