import time

import pytest

from app.fault_state import FaultStateManager


def test_no_active_fault_by_default():
    manager = FaultStateManager()
    assert manager.current_scenario() is None
    assert manager.status() == {"active": False}


def test_inject_activates_scenario():
    manager = FaultStateManager()
    manager.inject("db_connection_pool_exhaustion", duration_seconds=60)
    scenario = manager.current_scenario()
    assert scenario is not None
    assert scenario.name == "db_connection_pool_exhaustion"


def test_inject_unknown_scenario_raises():
    manager = FaultStateManager()
    with pytest.raises(ValueError):
        manager.inject("not_a_real_scenario", duration_seconds=60)


def test_resolve_clears_active_fault():
    manager = FaultStateManager()
    manager.inject("cache_hit_rate_collapse", duration_seconds=60)
    assert manager.current_scenario() is not None
    manager.resolve()
    assert manager.current_scenario() is None


def test_fault_auto_expires_after_duration():
    manager = FaultStateManager()
    manager.inject("auth_service_error_spike", duration_seconds=0.05)
    assert manager.current_scenario() is not None
    time.sleep(0.1)
    assert manager.current_scenario() is None


def test_status_reports_remaining_time_while_active():
    manager = FaultStateManager()
    manager.inject("db_connection_pool_exhaustion", duration_seconds=60)
    status = manager.status()
    assert status["active"] is True
    assert status["scenario"] == "db_connection_pool_exhaustion"
    assert 0 < status["remaining_seconds"] <= 60


def test_reinjecting_replaces_previous_fault():
    manager = FaultStateManager()
    manager.inject("db_connection_pool_exhaustion", duration_seconds=60)
    manager.inject("cache_hit_rate_collapse", duration_seconds=60)
    scenario = manager.current_scenario()
    assert scenario.name == "cache_hit_rate_collapse"