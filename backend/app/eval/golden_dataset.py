"""
Golden evaluation dataset.

Fixtures are static and versioned (`data/golden_incidents.json`) rather than
generated live from the sandbox app's random traffic generator. This is a
deliberate eval-methodology choice: a golden dataset must be reproducible —
the same incident must produce the same evidence every run, or a change in
Argus's accuracy score can't be distinguished from noise in the input data.
The sandbox app (Module 3) is for demoing and manual exploration; this
dataset is for scoring.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import List

from pydantic import BaseModel

_DEFAULT_DATASET_PATH = Path(__file__).parent / "data" / "golden_incidents.json"


class FixtureLog(BaseModel):
    service: str
    level: str
    message: str


class FixtureMetric(BaseModel):
    service: str
    metric_name: str
    value: float


class FixtureTrace(BaseModel):
    service: str
    operation: str
    duration_ms: float
    status: str


class GoldenIncident(BaseModel):
    id: str
    scenario_name: str
    title: str
    description: str
    expected_root_cause: str
    expected_keywords: List[str]
    fixture_logs: List[FixtureLog]
    fixture_metrics: List[FixtureMetric]
    fixture_traces: List[FixtureTrace]


def load_golden_dataset(path: Path | None = None) -> List[GoldenIncident]:
    dataset_path = path or _DEFAULT_DATASET_PATH
    raw = json.loads(dataset_path.read_text())
    return [GoldenIncident.model_validate(entry) for entry in raw]