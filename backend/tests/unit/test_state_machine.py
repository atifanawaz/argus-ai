import pytest

from app.core.exceptions import InvalidStateTransition
from app.core.state_machine import InvestigationState, InvestigationStateMachine


def test_initial_state_is_pending():
    sm = InvestigationStateMachine()
    assert sm.state == InvestigationState.PENDING


def test_valid_happy_path_transitions():
    sm = InvestigationStateMachine()
    sm.transition(InvestigationState.PLANNING)
    sm.transition(InvestigationState.GATHERING_EVIDENCE)
    sm.transition(InvestigationState.CHALLENGING)
    sm.transition(InvestigationState.SYNTHESIZING)
    sm.transition(InvestigationState.REPORTED)
    assert sm.state == InvestigationState.REPORTED
    assert sm.is_terminal()


def test_cannot_skip_challenging_stage():
    sm = InvestigationStateMachine()
    sm.transition(InvestigationState.PLANNING)
    sm.transition(InvestigationState.GATHERING_EVIDENCE)
    with pytest.raises(InvalidStateTransition):
        sm.transition(InvestigationState.SYNTHESIZING)


def test_cannot_transition_from_terminal_state():
    sm = InvestigationStateMachine()
    sm.transition(InvestigationState.PLANNING)
    sm.transition(InvestigationState.ABORTED_GUARDRAIL)
    assert sm.is_terminal()
    with pytest.raises(InvalidStateTransition):
        sm.transition(InvestigationState.GATHERING_EVIDENCE)


def test_guardrail_abort_reachable_from_any_active_state():
    for target in [
        InvestigationState.PLANNING,
        InvestigationState.GATHERING_EVIDENCE,
        InvestigationState.CHALLENGING,
        InvestigationState.SYNTHESIZING,
    ]:
        sm = InvestigationStateMachine()
        # walk to the target state first
        path = [
            InvestigationState.PLANNING,
            InvestigationState.GATHERING_EVIDENCE,
            InvestigationState.CHALLENGING,
            InvestigationState.SYNTHESIZING,
        ]
        for step in path:
            sm.transition(step)
            if step == target:
                break
        sm.transition(InvestigationState.ABORTED_GUARDRAIL)
        assert sm.state == InvestigationState.ABORTED_GUARDRAIL


def test_history_is_recorded_in_order():
    sm = InvestigationStateMachine()
    sm.transition(InvestigationState.PLANNING)
    sm.transition(InvestigationState.GATHERING_EVIDENCE)
    assert sm.history == [
        InvestigationState.PENDING,
        InvestigationState.PLANNING,
        InvestigationState.GATHERING_EVIDENCE,
    ]
