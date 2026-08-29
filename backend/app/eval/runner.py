"""
Evaluation runner.

Runs the full Module 1 orchestrator (real agents, real tool-use loop, real
guardrails) against every incident in the golden dataset, with each
incident's `ObservabilityStore` pre-seeded with fixed evidence fixtures
instead of live sandbox traffic. Grades each result with `KeywordGrader`
(always) and optionally `LLMJudgeGrader`, then aggregates into an
`EvalReport` with accuracy, cost, and duration statistics.

Usage:
    cd backend && PYTHONPATH=. python -m app.eval.runner
    cd backend && PYTHONPATH=. python -m app.eval.runner --judge
    cd backend && PYTHONPATH=. python -m app.eval.runner --dataset path/to/other.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List, Optional

from app.agents.orchestrator import InvestigationOrchestrator
from app.config import get_settings
from app.core.llm_client import LLMClient
from app.eval.golden_dataset import GoldenIncident, load_golden_dataset
from app.eval.grader import KeywordGrader, KeywordGradeResult, LLMJudgeGrader, LLMJudgeResult
from app.ingestion.store import LogEntry, MetricPoint, ObservabilityStore, TraceSpan

_REPORTS_DIR = Path(__file__).parent / "reports"
_ACCURACY_PASS_THRESHOLD = 0.66  # at least 2 of 3 golden incidents must pass for a CI gate to be meaningful


def seed_store(golden: GoldenIncident) -> ObservabilityStore:
    """Builds a fresh, isolated ObservabilityStore containing exactly this incident's
    fixture evidence — never the live sandbox app's traffic — so a run is reproducible."""
    store = ObservabilityStore()
    now = time.time()

    for log in golden.fixture_logs:
        store.write_log(LogEntry(timestamp=now, service=log.service, level=log.level, message=log.message))
    for metric in golden.fixture_metrics:
        store.write_metric(MetricPoint(timestamp=now, service=metric.service, metric_name=metric.metric_name, value=metric.value))
    for trace in golden.fixture_traces:
        store.write_trace(TraceSpan(
            trace_id="eval-trace", span_id=f"eval-span-{trace.operation}", service=trace.service,
            operation=trace.operation, duration_ms=trace.duration_ms, status=trace.status, timestamp=now,
        ))

    return store


@dataclass
class EvalResult:
    golden_id: str
    expected_root_cause: str
    actual_root_cause_summary: Optional[str]
    investigation_status: str
    keyword_grade: KeywordGradeResult
    llm_judge_grade: Optional[LLMJudgeResult]
    confidence: Optional[float]
    skeptic_verdict: Optional[str]
    cost_usd: float
    duration_seconds: float

    @property
    def passed(self) -> bool:
        return self.keyword_grade.passed


@dataclass
class EvalReport:
    results: List[EvalResult] = field(default_factory=list)

    @property
    def accuracy(self) -> float:
        if not self.results:
            return 0.0
        return sum(1 for r in self.results if r.passed) / len(self.results)

    @property
    def avg_cost_usd(self) -> float:
        if not self.results:
            return 0.0
        return statistics.fmean(r.cost_usd for r in self.results)

    @property
    def avg_duration_seconds(self) -> float:
        if not self.results:
            return 0.0
        return statistics.fmean(r.duration_seconds for r in self.results)

    def to_dict(self) -> dict:
        return {
            "accuracy": round(self.accuracy, 4),
            "avg_cost_usd": round(self.avg_cost_usd, 6),
            "avg_duration_seconds": round(self.avg_duration_seconds, 2),
            "results": [
                {
                    "golden_id": r.golden_id,
                    "passed": r.passed,
                    "expected_root_cause": r.expected_root_cause,
                    "actual_root_cause_summary": r.actual_root_cause_summary,
                    "investigation_status": r.investigation_status,
                    "keyword_score": round(r.keyword_grade.score, 3),
                    "matched_keywords": r.keyword_grade.matched_keywords,
                    "missing_keywords": r.keyword_grade.missing_keywords,
                    "llm_judge_verdict": r.llm_judge_grade.verdict if r.llm_judge_grade else None,
                    "llm_judge_reasoning": r.llm_judge_grade.reasoning if r.llm_judge_grade else None,
                    "confidence": r.confidence,
                    "skeptic_verdict": r.skeptic_verdict,
                    "cost_usd": round(r.cost_usd, 6),
                    "duration_seconds": round(r.duration_seconds, 2),
                }
                for r in self.results
            ],
        }


class EvalRunner:
    def __init__(
        self,
        orchestrator: InvestigationOrchestrator,
        keyword_grader: KeywordGrader,
        llm_judge: Optional[LLMJudgeGrader] = None,
    ):
        self._orchestrator = orchestrator
        self._keyword_grader = keyword_grader
        self._llm_judge = llm_judge

    async def run_single(self, golden: GoldenIncident) -> EvalResult:
        store = seed_store(golden)
        result = await self._orchestrator.investigate(golden.description, store)

        report = result.root_cause_report or {}
        actual_summary = report.get("root_cause_summary")
        actual_remediation = report.get("recommended_remediation", "")

        keyword_grade = self._keyword_grader.grade(
            actual_summary=actual_summary or "", actual_remediation=actual_remediation,
            expected_keywords=golden.expected_keywords,
        )

        judge_grade: Optional[LLMJudgeResult] = None
        judge_cost = 0.0
        if self._llm_judge is not None and actual_summary:
            judge_grade = await self._llm_judge.grade(golden.expected_root_cause, actual_summary)
            judge_cost = judge_grade.cost_usd

        investigation_cost = (result.guardrail_snapshot or {}).get("total_cost_usd", 0.0)

        return EvalResult(
            golden_id=golden.id,
            expected_root_cause=golden.expected_root_cause,
            actual_root_cause_summary=actual_summary,
            investigation_status=result.final_state.value,
            keyword_grade=keyword_grade,
            llm_judge_grade=judge_grade,
            confidence=report.get("confidence"),
            skeptic_verdict=result.skeptic_verdict,
            cost_usd=investigation_cost + judge_cost,
            duration_seconds=result.duration_seconds,
        )

    async def run_all(self, goldens: List[GoldenIncident]) -> EvalReport:
        results = [await self.run_single(golden) for golden in goldens]
        return EvalReport(results=results)


def _print_report(report: EvalReport) -> None:
    print(f"\n{'=' * 70}")
    print(f"ARGUS EVALUATION REPORT — {len(report.results)} golden incidents")
    print(f"{'=' * 70}")
    for r in report.results:
        status = "PASS" if r.passed else "FAIL"
        print(f"\n[{status}] {r.golden_id}  (keyword score: {r.keyword_grade.score:.2f}, status: {r.investigation_status})")
        print(f"  expected: {r.expected_root_cause}")
        print(f"  actual:   {r.actual_root_cause_summary}")
        if r.keyword_grade.missing_keywords:
            print(f"  missing keywords: {r.keyword_grade.missing_keywords}")
        if r.llm_judge_grade:
            print(f"  llm judge: {r.llm_judge_grade.verdict} — {r.llm_judge_grade.reasoning}")
        print(f"  cost: ${r.cost_usd:.4f}  duration: {r.duration_seconds:.1f}s")

    print(f"\n{'-' * 70}")
    print(f"Accuracy:         {report.accuracy * 100:.1f}%")
    print(f"Avg cost/diagnosis: ${report.avg_cost_usd:.4f}")
    print(f"Avg duration:     {report.avg_duration_seconds:.1f}s")
    print(f"{'=' * 70}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Argus evaluation harness against the golden dataset.")
    parser.add_argument("--judge", action="store_true", help="Also grade with an LLM judge (uses real API spend).")
    parser.add_argument("--dataset", type=Path, default=None, help="Path to an alternate golden dataset JSON file.")
    args = parser.parse_args()

    settings = get_settings()
    llm_client = LLMClient()
    orchestrator = InvestigationOrchestrator(llm_client=llm_client)
    keyword_grader = KeywordGrader()
    llm_judge = LLMJudgeGrader(llm_client, model=settings.triage_model) if args.judge else None

    runner = EvalRunner(orchestrator=orchestrator, keyword_grader=keyword_grader, llm_judge=llm_judge)
    goldens = load_golden_dataset(args.dataset)

    report = asyncio.run(runner.run_all(goldens))
    _print_report(report)

    _REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = _REPORTS_DIR / f"eval_report_{int(time.time())}.json"
    report_path.write_text(json.dumps(report.to_dict(), indent=2))
    print(f"Report written to {report_path}")

    return 0 if report.accuracy >= _ACCURACY_PASS_THRESHOLD else 1


if __name__ == "__main__":
    sys.exit(main())