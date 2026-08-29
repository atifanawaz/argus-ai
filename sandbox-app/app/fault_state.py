"""
Active fault state manager.

Tracks which scenario (if any) is currently "injected" and when it expires.
Kept as a small, dependency-free class so it can be unit tested without
spinning up FastAPI or the background traffic loop — the traffic generator
just asks `is_active()` / `current_scenario()` on every tick.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from threading import Lock
from typing import Optional

from app.scenarios import Scenario, get_scenario


@dataclass
class ActiveFault:
    scenario_name: str
    started_at: float
    expires_at: float


class FaultStateManager:
    def __init__(self) -> None:
        self._lock = Lock()
        self._active: Optional[ActiveFault] = None

    def inject(self, scenario_name: str, duration_seconds: float) -> ActiveFault:
        scenario = get_scenario(scenario_name)
        if scenario is None:
            raise ValueError(f"Unknown scenario: {scenario_name}")

        now = time.time()
        active = ActiveFault(scenario_name=scenario_name, started_at=now, expires_at=now + duration_seconds)
        with self._lock:
            self._active = active
        return active

    def resolve(self) -> None:
        with self._lock:
            self._active = None

    def current_scenario(self) -> Optional[Scenario]:
        """Returns the active scenario, auto-clearing it if its duration has elapsed."""
        with self._lock:
            if self._active is None:
                return None
            if time.time() >= self._active.expires_at:
                self._active = None
                return None
            return get_scenario(self._active.scenario_name)

    def status(self) -> dict:
        with self._lock:
            if self._active is None:
                return {"active": False}
            remaining = max(0.0, self._active.expires_at - time.time())
            return {
                "active": True,
                "scenario": self._active.scenario_name,
                "started_at": self._active.started_at,
                "expires_at": self._active.expires_at,
                "remaining_seconds": round(remaining, 1),
            }


_fault_manager_singleton: Optional[FaultStateManager] = None


def get_fault_manager() -> FaultStateManager:
    global _fault_manager_singleton
    if _fault_manager_singleton is None:
        _fault_manager_singleton = FaultStateManager()
    return _fault_manager_singleton