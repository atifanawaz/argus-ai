"""
Grading logic for the evaluation harness.

Two graders, deliberately different in cost and fidelity:

- `KeywordGrader` is free, deterministic, and runs in CI on every push
  (see `tests/eval/test_grader.py`). It checks whether Argus's root cause
  summary and remediation actually mention the specific technical nouns
  that matter (e.g. "connection pool", not just "there was an error").
  It's a blunt instrument by design — it can't be gamed by confident
  prose, only by actually naming the right cause.

- `LLMJudgeGrader` is optional, costs real API spend, and captures nuance
  the keyword grader can't: an answer that correctly identifies the cause
  in different words than the golden dataset ("pool of DB connections was
  fully used up" instead of "connection pool exhaustion") should still
  pass. Real eval methodology blends both: cheap deterministic checks as
  a fast, gameable-resistant floor, plus an LLM judge for semantic credit.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import List, Optional

from app.core.llm_client import LLMClient

_KEYWORD_PASS_THRESHOLD = 0.5

_JUDGE_SYSTEM_PROMPT = """You are grading an AI incident-response system's root cause \
diagnosis against a known-correct ground truth answer. You will be given the ground truth \
and the system's actual answer. Judge whether the system's answer correctly identifies the \
SAME underlying root cause as the ground truth, even if worded differently — do not penalize \
paraphrasing, only penalize identifying a different or vaguer cause.

Respond ONLY with a JSON object of this exact shape:

{
  "verdict": "<CORRECT | PARTIALLY_CORRECT | INCORRECT>",
  "reasoning": "<one sentence explaining the verdict>"
}"""


@dataclass
class KeywordGradeResult:
    score: float
    passed: bool
    matched_keywords: List[str] = field(default_factory=list)
    missing_keywords: List[str] = field(default_factory=list)


class KeywordGrader:
    def __init__(self, pass_threshold: float = _KEYWORD_PASS_THRESHOLD):
        self._pass_threshold = pass_threshold

    def grade(self, actual_summary: str, actual_remediation: str, expected_keywords: List[str]) -> KeywordGradeResult:
        haystack = f"{actual_summary} {actual_remediation}".lower()

        matched = [kw for kw in expected_keywords if kw.lower() in haystack]
        missing = [kw for kw in expected_keywords if kw.lower() not in haystack]

        score = len(matched) / len(expected_keywords) if expected_keywords else 0.0
        return KeywordGradeResult(
            score=score, passed=score >= self._pass_threshold, matched_keywords=matched, missing_keywords=missing,
        )


@dataclass
class LLMJudgeResult:
    verdict: str
    reasoning: str
    cost_usd: float


class LLMJudgeGrader:
    def __init__(self, llm_client: LLMClient, model: str):
        self._llm = llm_client
        self._model = model

    async def grade(self, expected_root_cause: str, actual_summary: str) -> LLMJudgeResult:
        response = await self._llm.call(
            model=self._model,
            system=_JUDGE_SYSTEM_PROMPT,
            messages=[{
                "role": "user",
                "content": f"Ground truth: {expected_root_cause}\n\nSystem's answer: {actual_summary}",
            }],
        )
        parsed = _parse_judge_json(response.text)
        return LLMJudgeResult(
            verdict=parsed.get("verdict", "UNKNOWN"),
            reasoning=parsed.get("reasoning", ""),
            cost_usd=response.cost_usd,
        )


def _parse_judge_json(text: str) -> dict:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1:
        return {}
    try:
        return json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError:
        return {}