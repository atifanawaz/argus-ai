from unittest.mock import AsyncMock

import pytest

from app.agents.orchestrator import InvestigationOrchestrator, InvestigationResult
from app.core.state_machine import InvestigationState
from app.eval.golden_dataset import load_golden_dataset
from app.eval.grader import KeywordGrader
from app.eval.runner import EvalRunner, seed_store


def _make_result(root_cause_summary: str, remediation: str = "", cost: float = 0.03, duration: float = 1.2) -> InvestigationResult:
    return InvestigationResult(
        investigation_id="fake",
        final_state=InvestigationState.REPORTED,
        hypothesis="a hypothesis",
        root_cause_report={
            "root_cause_summary": root_cause_summary,
            "confidence": 0.8,
            "evidence_citations": [],
            "recommended_remediation": remediation,
            "caveats": "",
        },
        skeptic_verdict="SUPPORTED",
        all_steps=[],
        guardrail_snapshot={"steps_taken": 3, "total_cost_usd": cost, "elapsed_seconds": duration, "tool_calls_by_agent": {}},
        duration_seconds=duration,
    )


class TestSeedStore:
    def test_seeds_logs_metrics_and_traces_from_fixtures(self):
        golden = load_golden_dataset()[0]  # db_connection_pool_exhaustion
        store = seed_store(golden)

        logs = store.query_logs(service="checkout-api")
        metrics = store.query_metrics(service="checkout-api", metric_name="latency_ms")
        traces = store.query_traces(service="checkout-api")

        assert len(logs) == len(golden.fixture_logs)
        assert len(metrics) == 1
        assert metrics[0].value == golden.fixture_metrics[0].value
        assert len(traces) == len(golden.fixture_traces)

    def test_each_call_produces_an_isolated_store(self):
        golden = load_golden_dataset()[0]
        store_a = seed_store(golden)
        store_b = seed_store(golden)
        store_a.reset()

        assert len(store_a.query_logs()) == 0
        assert len(store_b.query_logs()) == len(golden.fixture_logs)


class TestEvalRunnerSingle:
    @pytest.mark.asyncio
    async def test_correct_diagnosis_passes(self):
        golden = load_golden_dataset()[0]  # expects: database, connection pool, checkout-api, timeout
        orchestrator = AsyncMock(spec=InvestigationOrchestrator)
        orchestrator.investigate = AsyncMock(
            return_value=_make_result("Database connection pool exhaustion on checkout-api caused timeouts.")
        )

        runner = EvalRunner(orchestrator=orchestrator, keyword_grader=KeywordGrader())
        result = await runner.run_single(golden)

        assert result.passed is True
        assert result.keyword_grade.score == 1.0
        assert result.cost_usd == pytest.approx(0.03)
        assert result.investigation_status == "reported"

    @pytest.mark.asyncio
    async def test_wrong_diagnosis_fails(self):
        golden = load_golden_dataset()[0]
        orchestrator = AsyncMock(spec=InvestigationOrchestrator)
        orchestrator.investigate = AsyncMock(return_value=_make_result("The server had a generic problem."))

        runner = EvalRunner(orchestrator=orchestrator, keyword_grader=KeywordGrader())
        result = await runner.run_single(golden)

        assert result.passed is False
        assert result.keyword_grade.score == 0.0

    @pytest.mark.asyncio
    async def test_missing_root_cause_report_grades_as_failure_not_crash(self):
        golden = load_golden_dataset()[0]
        orchestrator = AsyncMock(spec=InvestigationOrchestrator)
        orchestrator.investigate = AsyncMock(return_value=InvestigationResult(
            investigation_id="fake", final_state=InvestigationState.ABORTED_GUARDRAIL,
            all_steps=[], guardrail_snapshot={"total_cost_usd": 0.01}, duration_seconds=0.5,
            error="Investigation exceeded maximum reasoning steps.",
        ))

        runner = EvalRunner(orchestrator=orchestrator, keyword_grader=KeywordGrader())
        result = await runner.run_single(golden)

        assert result.passed is False
        assert result.actual_root_cause_summary is None
        assert result.investigation_status == "aborted_guardrail"


class TestEvalRunnerAll:
    @pytest.mark.asyncio
    async def test_aggregates_accuracy_across_mixed_results(self):
        goldens = load_golden_dataset()
        correct_summaries = {
            "db_connection_pool_exhaustion": "Database connection pool exhaustion on checkout-api caused timeouts.",
            "cache_hit_rate_collapse": "redis-cache eviction storm due to memory limit caused a cache hit-rate collapse.",
            "auth_service_error_spike": "Something unrelated went wrong.",  # deliberately wrong
        }

        async def fake_investigate(description, store):
            for golden in goldens:
                if golden.description == description:
                    return _make_result(correct_summaries[golden.id])
            raise AssertionError("Unexpected description")

        orchestrator = AsyncMock(spec=InvestigationOrchestrator)
        orchestrator.investigate = AsyncMock(side_effect=fake_investigate)

        runner = EvalRunner(orchestrator=orchestrator, keyword_grader=KeywordGrader())
        report = await runner.run_all(goldens)

        assert len(report.results) == 3
        assert report.accuracy == pytest.approx(2 / 3)
        assert report.avg_cost_usd == pytest.approx(0.03)

    @pytest.mark.asyncio
    async def test_report_to_dict_is_json_serializable(self):
        import json

        goldens = load_golden_dataset()[:1]
        orchestrator = AsyncMock(spec=InvestigationOrchestrator)
        orchestrator.investigate = AsyncMock(
            return_value=_make_result("Database connection pool exhaustion on checkout-api caused timeouts.")
        )

        runner = EvalRunner(orchestrator=orchestrator, keyword_grader=KeywordGrader())
        report = await runner.run_all(goldens)

        serialized = json.dumps(report.to_dict())
        assert "db_connection_pool_exhaustion" in serialized

import pytest

from app.agents.orchestrator import InvestigationOrchestrator, InvestigationResult
from app.core.state_machine import InvestigationState
from app.eval.golden_dataset import load_golden_dataset
from app.eval.grader import KeywordGrader
from app.eval.runner import EvalRunner, seed_store


def _make_result(root_cause_summary: str, remediation: str = "", cost: float = 0.03, duration: float = 1.2) -> InvestigationResult:
    return InvestigationResult(
        investigation_id="fake",
        final_state=InvestigationState.REPORTED,
        hypothesis="a hypothesis",
        root_cause_report={
            "root_cause_summary": root_cause_summary,
            "confidence": 0.8,
            "evidence_citations": [],
            "recommended_remediation": remediation,
            "caveats": "",
        },
        skeptic_verdict="SUPPORTED",
        all_steps=[],
        guardrail_snapshot={"steps_taken": 3, "total_cost_usd": cost, "elapsed_seconds": duration, "tool_calls_by_agent": {}},
        duration_seconds=duration,
    )


class TestSeedStore:
    def test_seeds_logs_metrics_and_traces_from_fixtures(self):
        golden = load_golden_dataset()[0]  # db_connection_pool_exhaustion
        store = seed_store(golden)

        logs = store.query_logs(service="checkout-api")
        metrics = store.query_metrics(service="checkout-api", metric_name="latency_ms")
        traces = store.query_traces(service="checkout-api")

        assert len(logs) == len(golden.fixture_logs)
        assert len(metrics) == 1
        assert metrics[0].value == golden.fixture_metrics[0].value
        assert len(traces) == len(golden.fixture_traces)

    def test_each_call_produces_an_isolated_store(self):
        golden = load_golden_dataset()[0]
        store_a = seed_store(golden)
        store_b = seed_store(golden)
        store_a.reset()

        assert len(store_a.query_logs()) == 0
        assert len(store_b.query_logs()) == len(golden.fixture_logs)


class TestEvalRunnerSingle:
    @pytest.mark.asyncio
    async def test_correct_diagnosis_passes(self):
        golden = load_golden_dataset()[0]  # expects: database, connection pool, checkout-api, timeout
        orchestrator = AsyncMock(spec=InvestigationOrchestrator)
        orchestrator.investigate = AsyncMock(
            return_value=_make_result("Database connection pool exhaustion on checkout-api caused timeouts.")
        )

        runner = EvalRunner(orchestrator=orchestrator, keyword_grader=KeywordGrader())
        result = await runner.run_single(golden)

        assert result.passed is True
        assert result.keyword_grade.score == 1.0
        assert result.cost_usd == pytest.approx(0.03)
        assert result.investigation_status == "reported"

    @pytest.mark.asyncio
    async def test_wrong_diagnosis_fails(self):
        golden = load_golden_dataset()[0]
        orchestrator = AsyncMock(spec=InvestigationOrchestrator)
        orchestrator.investigate = AsyncMock(return_value=_make_result("The server had a generic problem."))

        runner = EvalRunner(orchestrator=orchestrator, keyword_grader=KeywordGrader())
        result = await runner.run_single(golden)

        assert result.passed is False
        assert result.keyword_grade.score == 0.0

    @pytest.mark.asyncio
    async def test_missing_root_cause_report_grades_as_failure_not_crash(self):
        golden = load_golden_dataset()[0]
        orchestrator = AsyncMock(spec=InvestigationOrchestrator)
        orchestrator.investigate = AsyncMock(return_value=InvestigationResult(
            investigation_id="fake", final_state=InvestigationState.ABORTED_GUARDRAIL,
            all_steps=[], guardrail_snapshot={"total_cost_usd": 0.01}, duration_seconds=0.5,
            error="Investigation exceeded maximum reasoning steps.",
        ))

        runner = EvalRunner(orchestrator=orchestrator, keyword_grader=KeywordGrader())
        result = await runner.run_single(golden)

        assert result.passed is False
        assert result.actual_root_cause_summary is None
        assert result.investigation_status == "aborted_guardrail"


class TestEvalRunnerAll:
    @pytest.mark.asyncio
    async def test_aggregates_accuracy_across_mixed_results(self):
        goldens = load_golden_dataset()
        correct_summaries = {
            "db_connection_pool_exhaustion": "Database connection pool exhaustion on checkout-api caused timeouts.",
            "cache_hit_rate_collapse": "redis-cache eviction storm due to memory limit caused a cache hit-rate collapse.",
            "auth_service_error_spike": "Something unrelated went wrong.",  # deliberately wrong
        }

        async def fake_investigate(description, store):
            for golden in goldens:
                if golden.description == description:
                    return _make_result(correct_summaries[golden.id])
            raise AssertionError("Unexpected description")

        orchestrator = AsyncMock(spec=InvestigationOrchestrator)
        orchestrator.investigate = AsyncMock(side_effect=fake_investigate)

        runner = EvalRunner(orchestrator=orchestrator, keyword_grader=KeywordGrader())
        report = await runner.run_all(goldens)

        assert len(report.results) == 3
        assert report.accuracy == pytest.approx(2 / 3)
        assert report.avg_cost_usd == pytest.approx(0.03)

    @pytest.mark.asyncio
    async def test_report_to_dict_is_json_serializable(self):
        import json

        goldens = load_golden_dataset()[:1]
        orchestrator = AsyncMock(spec=InvestigationOrchestrator)
        orchestrator.investigate = AsyncMock(
            return_value=_make_result("Database connection pool exhaustion on checkout-api caused timeouts.")
        )

        runner = EvalRunner(orchestrator=orchestrator, keyword_grader=KeywordGrader())
        report = await runner.run_all(goldens)

        serialized = json.dumps(report.to_dict())
        assert "db_connection_pool_exhaustion" in serialized

import pytest

from app.agents.orchestrator import InvestigationOrchestrator, InvestigationResult
from app.core.state_machine import InvestigationState
from app.eval.golden_dataset import load_golden_dataset
from app.eval.grader import KeywordGrader
from app.eval.runner import EvalRunner, seed_store


def _make_result(root_cause_summary: str, remediation: str = "", cost: float = 0.03, duration: float = 1.2) -> InvestigationResult:
    return InvestigationResult(
        investigation_id="fake",
        final_state=InvestigationState.REPORTED,
        hypothesis="a hypothesis",
        root_cause_report={
            "root_cause_summary": root_cause_summary,
            "confidence": 0.8,
            "evidence_citations": [],
            "recommended_remediation": remediation,
            "caveats": "",
        },
        skeptic_verdict="SUPPORTED",
        all_steps=[],
        guardrail_snapshot={"steps_taken": 3, "total_cost_usd": cost, "elapsed_seconds": duration, "tool_calls_by_agent": {}},
        duration_seconds=duration,
    )


class TestSeedStore:
    def test_seeds_logs_metrics_and_traces_from_fixtures(self):
        golden = load_golden_dataset()[0]  # db_connection_pool_exhaustion
        store = seed_store(golden)

        logs = store.query_logs(service="checkout-api")
        metrics = store.query_metrics(service="checkout-api", metric_name="latency_ms")
        traces = store.query_traces(service="checkout-api")

        assert len(logs) == len(golden.fixture_logs)
        assert len(metrics) == 1
        assert metrics[0].value == golden.fixture_metrics[0].value
        assert len(traces) == len(golden.fixture_traces)

    def test_each_call_produces_an_isolated_store(self):
        golden = load_golden_dataset()[0]
        store_a = seed_store(golden)
        store_b = seed_store(golden)
        store_a.reset()

        assert len(store_a.query_logs()) == 0
        assert len(store_b.query_logs()) == len(golden.fixture_logs)


class TestEvalRunnerSingle:
    @pytest.mark.asyncio
    async def test_correct_diagnosis_passes(self):
        golden = load_golden_dataset()[0]  # expects: database, connection pool, checkout-api, timeout
        orchestrator = AsyncMock(spec=InvestigationOrchestrator)
        orchestrator.investigate = AsyncMock(
            return_value=_make_result("Database connection pool exhaustion on checkout-api caused timeouts.")
        )

        runner = EvalRunner(orchestrator=orchestrator, keyword_grader=KeywordGrader())
        result = await runner.run_single(golden)

        assert result.passed is True
        assert result.keyword_grade.score == 1.0
        assert result.cost_usd == pytest.approx(0.03)
        assert result.investigation_status == "reported"

    @pytest.mark.asyncio
    async def test_wrong_diagnosis_fails(self):
        golden = load_golden_dataset()[0]
        orchestrator = AsyncMock(spec=InvestigationOrchestrator)
        orchestrator.investigate = AsyncMock(return_value=_make_result("The server had a generic problem."))

        runner = EvalRunner(orchestrator=orchestrator, keyword_grader=KeywordGrader())
        result = await runner.run_single(golden)

        assert result.passed is False
        assert result.keyword_grade.score == 0.0

    @pytest.mark.asyncio
    async def test_missing_root_cause_report_grades_as_failure_not_crash(self):
        golden = load_golden_dataset()[0]
        orchestrator = AsyncMock(spec=InvestigationOrchestrator)
        orchestrator.investigate = AsyncMock(return_value=InvestigationResult(
            investigation_id="fake", final_state=InvestigationState.ABORTED_GUARDRAIL,
            all_steps=[], guardrail_snapshot={"total_cost_usd": 0.01}, duration_seconds=0.5,
            error="Investigation exceeded maximum reasoning steps.",
        ))

        runner = EvalRunner(orchestrator=orchestrator, keyword_grader=KeywordGrader())
        result = await runner.run_single(golden)

        assert result.passed is False
        assert result.actual_root_cause_summary is None
        assert result.investigation_status == "aborted_guardrail"


class TestEvalRunnerAll:
    @pytest.mark.asyncio
    async def test_aggregates_accuracy_across_mixed_results(self):
        goldens = load_golden_dataset()
        correct_summaries = {
            "db_connection_pool_exhaustion": "Database connection pool exhaustion on checkout-api caused timeouts.",
            "cache_hit_rate_collapse": "redis-cache eviction storm due to memory limit caused a cache hit-rate collapse.",
            "auth_service_error_spike": "Something unrelated went wrong.",  # deliberately wrong
        }

        async def fake_investigate(description, store):
            for golden in goldens:
                if golden.description == description:
                    return _make_result(correct_summaries[golden.id])
            raise AssertionError("Unexpected description")

        orchestrator = AsyncMock(spec=InvestigationOrchestrator)
        orchestrator.investigate = AsyncMock(side_effect=fake_investigate)

        runner = EvalRunner(orchestrator=orchestrator, keyword_grader=KeywordGrader())
        report = await runner.run_all(goldens)

        assert len(report.results) == 3
        assert report.accuracy == pytest.approx(2 / 3)
        assert report.avg_cost_usd == pytest.approx(0.03)

    @pytest.mark.asyncio
    async def test_report_to_dict_is_json_serializable(self):
        import json

        goldens = load_golden_dataset()[:1]
        orchestrator = AsyncMock(spec=InvestigationOrchestrator)
        orchestrator.investigate = AsyncMock(
            return_value=_make_result("Database connection pool exhaustion on checkout-api caused timeouts.")
        )

        runner = EvalRunner(orchestrator=orchestrator, keyword_grader=KeywordGrader())
        report = await runner.run_all(goldens)

        serialized = json.dumps(report.to_dict())
        assert "db_connection_pool_exhaustion" in serialized
