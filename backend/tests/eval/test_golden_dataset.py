from app.eval.golden_dataset import load_golden_dataset


def test_loads_all_golden_incidents():
    goldens = load_golden_dataset()
    assert len(goldens) == 3


def test_all_ids_are_unique():
    goldens = load_golden_dataset()
    ids = [g.id for g in goldens]
    assert len(ids) == len(set(ids))


def test_every_incident_has_expected_keywords():
    goldens = load_golden_dataset()
    for golden in goldens:
        assert len(golden.expected_keywords) > 0, golden.id


def test_every_incident_has_nonempty_fixture_evidence():
    goldens = load_golden_dataset()
    for golden in goldens:
        assert len(golden.fixture_logs) > 0, golden.id
        assert len(golden.fixture_metrics) > 0, golden.id
        assert len(golden.fixture_traces) > 0, golden.id


def test_every_incident_has_a_description_long_enough_for_the_orchestrator():
    # Mirrors the >=10 char minimum enforced by IncidentCreate in Module 2's schema,
    # so a golden incident can never silently fail validation if run through the API.
    goldens = load_golden_dataset()
    for golden in goldens:
        assert len(golden.description) >= 10, golden.id


def test_fixture_traces_include_error_status_matching_the_fault():
    goldens = load_golden_dataset()
    for golden in goldens:
        statuses = {trace.status for trace in golden.fixture_traces}
        assert "error" in statuses, golden.id