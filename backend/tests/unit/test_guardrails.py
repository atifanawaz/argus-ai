import pytest

from app.core.exceptions import GuardrailViolation
from app.core.guardrails import GuardrailMonitor


def make_monitor(**overrides):
    defaults = dict(max_steps=5, max_tool_calls_per_agent=3, max_cost_usd=1.0, max_repeat_tool_calls=2)
    defaults.update(overrides)
    return GuardrailMonitor(**defaults)


class TestStepBudget:
    def test_allows_steps_within_budget(self):
        monitor = make_monitor(max_steps=3)
        monitor.register_step()
        monitor.register_step()
        monitor.register_step()
        assert monitor.steps_taken == 3

    def test_raises_when_step_budget_exceeded(self):
        monitor = make_monitor(max_steps=2)
        monitor.register_step()
        monitor.register_step()
        with pytest.raises(GuardrailViolation) as exc_info:
            monitor.register_step()
        assert exc_info.value.budget_name == "max_steps"


class TestCostBudget:
    def test_allows_cost_within_budget(self):
        monitor = make_monitor(max_cost_usd=1.0)
        monitor.register_cost(0.5)
        monitor.register_cost(0.4)
        assert monitor.total_cost_usd == pytest.approx(0.9)

    def test_raises_when_cost_budget_exceeded(self):
        monitor = make_monitor(max_cost_usd=1.0)
        monitor.register_cost(0.7)
        with pytest.raises(GuardrailViolation) as exc_info:
            monitor.register_cost(0.5)
        assert exc_info.value.budget_name == "max_cost_usd"


class TestToolCallBudget:
    def test_allows_calls_within_per_agent_budget(self):
        monitor = make_monitor(max_tool_calls_per_agent=3)
        monitor.register_tool_call("log_agent", "query_logs", {"service": "a"})
        monitor.register_tool_call("log_agent", "query_logs", {"service": "b"})
        assert len(monitor.tool_calls_by_agent["log_agent"]) == 2

    def test_raises_when_per_agent_budget_exceeded(self):
        monitor = make_monitor(max_tool_calls_per_agent=2)
        monitor.register_tool_call("log_agent", "query_logs", {"service": "a"})
        monitor.register_tool_call("log_agent", "query_logs", {"service": "b"})
        with pytest.raises(GuardrailViolation) as exc_info:
            monitor.register_tool_call("log_agent", "query_logs", {"service": "c"})
        assert exc_info.value.budget_name == "max_tool_calls_per_agent"

    def test_different_agents_have_independent_budgets(self):
        monitor = make_monitor(max_tool_calls_per_agent=1)
        monitor.register_tool_call("log_agent", "query_logs", {"service": "a"})
        monitor.register_tool_call("metrics_agent", "query_metrics", {"metric_name": "cpu"})
        assert len(monitor.tool_calls_by_agent["log_agent"]) == 1
        assert len(monitor.tool_calls_by_agent["metrics_agent"]) == 1


class TestLoopDetection:
    def test_identical_repeated_call_raises(self):
        # max_repeat_tool_calls=2 means: up to 2 identical calls are tolerated
        # (an agent re-checking the same query once is normal), the 3rd identical
        # call is treated as a loop and blocked.
        monitor = make_monitor(max_tool_calls_per_agent=10, max_repeat_tool_calls=2)
        args = {"service": "checkout-api", "level": "ERROR"}
        monitor.register_tool_call("log_agent", "query_logs", args)
        monitor.register_tool_call("log_agent", "query_logs", args)
        with pytest.raises(GuardrailViolation) as exc_info:
            monitor.register_tool_call("log_agent", "query_logs", args)
        assert exc_info.value.budget_name == "max_repeat_tool_calls"

    def test_different_arguments_do_not_trigger_loop_detection(self):
        monitor = make_monitor(max_tool_calls_per_agent=10, max_repeat_tool_calls=2)
        monitor.register_tool_call("log_agent", "query_logs", {"service": "a"})
        monitor.register_tool_call("log_agent", "query_logs", {"service": "b"})
        monitor.register_tool_call("log_agent", "query_logs", {"service": "c"})
        assert len(monitor.tool_calls_by_agent["log_agent"]) == 3


class TestEvidenceSufficiency:
    def test_passes_with_enough_evidence(self):
        monitor = make_monitor()
        monitor.assert_sufficient_evidence(["evidence_1", "evidence_2"], min_items=1)

    def test_raises_with_no_evidence(self):
        monitor = make_monitor()
        with pytest.raises(GuardrailViolation) as exc_info:
            monitor.assert_sufficient_evidence([], min_items=1)
        assert exc_info.value.budget_name == "min_evidence_items"


class TestSnapshot:
    def test_snapshot_reflects_recorded_activity(self):
        monitor = make_monitor()
        monitor.register_step()
        monitor.register_cost(0.05)
        monitor.register_tool_call("log_agent", "query_logs", {"service": "a"})
        snapshot = monitor.snapshot()
        assert snapshot["steps_taken"] == 1
        assert snapshot["total_cost_usd"] == pytest.approx(0.05)
        assert snapshot["tool_calls_by_agent"]["log_agent"] == 1
