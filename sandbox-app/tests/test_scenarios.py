from app.scenarios import ALL_SCENARIOS, get_scenario, list_scenarios


def test_all_scenarios_have_unique_names():
    names = [s.name for s in list_scenarios()]
    assert len(names) == len(set(names))


def test_all_scenarios_have_nonempty_expected_root_cause():
    for scenario in list_scenarios():
        assert scenario.expected_root_cause.strip() != ""


def test_get_scenario_returns_none_for_unknown_name():
    assert get_scenario("does_not_exist") is None


def test_get_scenario_returns_correct_scenario():
    scenario = get_scenario("db_connection_pool_exhaustion")
    assert scenario is not None
    assert scenario.affected_service == "checkout-api"


class TestHealthyVsFaultyTicksAreDistinguishable:
    """The whole point of a scenario is that Argus's agents can tell healthy
    telemetry apart from faulty telemetry. Assert that distinction actually
    exists in the generated data, for every scenario."""

    def test_faulty_metrics_are_worse_than_healthy_metrics(self):
        for scenario in list_scenarios():
            _, healthy_metrics, _ = scenario.healthy_tick()
            _, faulty_metrics, _ = scenario.faulty_tick()

            healthy_by_name = {name: value for _, name, value in healthy_metrics}
            faulty_by_name = {name: value for _, name, value in faulty_metrics}

            assert set(healthy_by_name.keys()) == set(faulty_by_name.keys()), scenario.name

            # At least one metric must move in the "bad" direction. We don't assert a
            # fixed direction (some metrics like cache_hit_rate_percent get worse by
            # decreasing, others like latency_ms get worse by increasing) — we just
            # assert the faulty tick is never identical to the healthy baseline.
            assert healthy_by_name != faulty_by_name, scenario.name

    def test_faulty_traces_include_error_status(self):
        for scenario in list_scenarios():
            _, _, faulty_traces = scenario.faulty_tick()
            statuses = {status for _, _, _, status in faulty_traces}
            assert "error" in statuses, scenario.name

    def test_healthy_traces_do_not_include_error_status(self):
        for scenario in list_scenarios():
            _, _, healthy_traces = scenario.healthy_tick()
            statuses = {status for _, _, _, status in healthy_traces}
            assert "error" not in statuses, scenario.name

    def test_faulty_logs_include_error_or_critical_level(self):
        for scenario in list_scenarios():
            faulty_logs, _, _ = scenario.faulty_tick()
            levels = {level for _, level, _ in faulty_logs}
            assert levels & {"ERROR", "CRITICAL"}, scenario.name