"""
Sandbox app entrypoint.

Run with: `uvicorn app.main:app --host 0.0.0.0 --port 8090`

On startup, spawns the `TrafficGenerator` as a background asyncio task that
continuously posts synthetic telemetry to the Argus backend. The endpoints
here let a demo (or an automated eval run in Module 5) inject a specific
fault scenario, giving Argus's agents something real, time-bounded, and
ground-truthed to investigate.
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app.config import get_sandbox_settings
from app.fault_state import get_fault_manager
from app.scenarios import list_scenarios
from app.telemetry_client import TelemetryClient
from app.traffic_generator import TrafficGenerator

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("sandbox.main")

settings = get_sandbox_settings()
fault_manager = get_fault_manager()
telemetry_client = TelemetryClient(settings)
traffic_generator = TrafficGenerator(settings, telemetry_client, fault_manager)


@asynccontextmanager
async def lifespan(app: FastAPI):
    generator_task = asyncio.create_task(traffic_generator.run_forever())
    logger.info("Sandbox app started; traffic generator running.")
    try:
        yield
    finally:
        traffic_generator.stop()
        generator_task.cancel()
        await telemetry_client.close()
        logger.info("Sandbox app shut down.")


app = FastAPI(
    title="Argus Sandbox App", description="Fault-injectable demo microservice for Argus.",
    version="0.3.0", lifespan=lifespan,
)


class InjectFaultRequest(BaseModel):
    duration_seconds: float = 120.0


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/scenarios")
def get_scenarios() -> list[dict]:
    return [
        {
            "name": s.name,
            "display_name": s.display_name,
            "affected_service": s.affected_service,
            "description": s.description,
        }
        for s in list_scenarios()
    ]


@app.post("/faults/{scenario_name}/inject")
def inject_fault(scenario_name: str, payload: InjectFaultRequest) -> dict:
    try:
        active = fault_manager.inject(scenario_name, payload.duration_seconds)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    logger.info("Fault injected: %s for %ss", scenario_name, payload.duration_seconds)
    return {
        "injected": True,
        "scenario": active.scenario_name,
        "expires_at": active.expires_at,
        "duration_seconds": payload.duration_seconds,
    }


@app.post("/faults/resolve")
def resolve_fault() -> dict:
    fault_manager.resolve()
    logger.info("Fault manually resolved.")
    return {"resolved": True}


@app.get("/faults/status")
def fault_status() -> dict:
    return fault_manager.status()