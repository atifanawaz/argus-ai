"""
Background traffic generator.

Runs as an asyncio task for the lifetime of the sandbox app. On every tick,
for each simulated service it emits either healthy or faulty telemetry
depending on whether a fault scenario targeting that service is currently
active (per `FaultStateManager`), and posts it to the backend via
`TelemetryClient`. This is what gives Argus's agents something real to
investigate: query_logs/query_metrics/query_traces against the backend's
`ObservabilityStore` return data that actually originated here.
"""
from __future__ import annotations

import asyncio
import logging

from app.config import SandboxSettings
from app.fault_state import FaultStateManager
from app.scenarios import ALL_SCENARIOS, Scenario
from app.telemetry_client import TelemetryClient

logger = logging.getLogger("sandbox.traffic_generator")

SERVICE_TO_SCENARIO: dict[str, Scenario] = {s.affected_service: s for s in ALL_SCENARIOS.values()}


class TrafficGenerator:
    def __init__(self, settings: SandboxSettings, telemetry_client: TelemetryClient, fault_manager: FaultStateManager):
        self._settings = settings
        self._telemetry_client = telemetry_client
        self._fault_manager = fault_manager
        self._running = False

    async def tick(self) -> None:
        active_scenario = self._fault_manager.current_scenario()

        for service in self._settings.services:
            scenario = SERVICE_TO_SCENARIO.get(service)
            if scenario is None:
                continue

            if active_scenario is not None and active_scenario.affected_service == service:
                logs, metrics, traces = scenario.faulty_tick()
            else:
                logs, metrics, traces = scenario.healthy_tick()

            await self._telemetry_client.send_logs(logs)
            await self._telemetry_client.send_metrics(metrics)
            await self._telemetry_client.send_traces(traces)

    async def run_forever(self) -> None:
        self._running = True
        logger.info("Traffic generator started, tick interval=%ss", self._settings.tick_interval_seconds)
        while self._running:
            try:
                await self.tick()
            except Exception:  # noqa: BLE001 — the generator loop must never die
                logger.exception("Traffic generator tick failed; continuing.")
            await asyncio.sleep(self._settings.tick_interval_seconds)

    def stop(self) -> None:
        self._running = False