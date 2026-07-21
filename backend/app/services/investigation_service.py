"""
Investigation service layer.

This is the seam between the HTTP/persistence world (Module 2) and the
agent subsystem (Module 1, untouched). It:

  1. Creates the `Investigation` DB row synchronously so the API can return
     an id immediately (the client does not block on the full agent run).
  2. Runs `InvestigationOrchestrator.investigate()` in a background asyncio
     task using its own DB session (a background task outlives the request
     that spawned it, so it cannot reuse the request-scoped session from
     `get_db`).
  3. Persists the final `InvestigationResult` and every `AgentStep` it
     produced.
  4. Publishes events to `BroadcastService` so connected WebSocket clients
     see the run progress — see the module-level docstring in
     `broadcast_service.py` for the precise semantics of what "progress"
     means given Module 1 has no internal callback hook.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.agents.orchestrator import InvestigationOrchestrator, InvestigationResult
from app.ingestion.store import ObservabilityStore
from app.models.incident import Incident
from app.models.investigation import Investigation
from app.models.agent_trace import AgentTraceStep
from app.services.broadcast_service import BroadcastService, InvestigationEvent

logger = logging.getLogger("argus.investigation_service")

# Small pacing delay between step broadcasts so the frontend's "agent thought
# stream" reveals reasoning progressively rather than dumping the whole trace
# in a single WebSocket frame. This is a deliberate UX choice, not a
# performance artifact — see the streaming note in Module 2's introduction.
_STEP_REPLAY_DELAY_SECONDS = 0.15


class InvestigationService:
    def __init__(
        self,
        db: Session,
        orchestrator: InvestigationOrchestrator,
        store: ObservabilityStore,
        broadcaster: BroadcastService,
        session_factory: sessionmaker,
    ):
        self._db = db
        self._orchestrator = orchestrator
        self._store = store
        self._broadcaster = broadcaster
        self._session_factory = session_factory

    def start_investigation(self, incident: Incident) -> Investigation:
        investigation = Investigation(incident_id=incident.id, status="pending")
        self._db.add(investigation)
        self._db.commit()
        self._db.refresh(investigation)

        asyncio.create_task(self._run(str(investigation.id), incident.description))
        return investigation

    async def _run(self, investigation_id: str, incident_description: str) -> None:
        db = self._session_factory()
        try:
            investigation = db.get(Investigation, uuid.UUID(investigation_id))
            if investigation is None:
                logger.error("Investigation %s vanished before background run started.", investigation_id)
                return

            investigation.status = "planning"
            db.commit()
            await self._broadcaster.publish(
                InvestigationEvent(event_type="investigation.started", investigation_id=investigation_id)
            )

            result: InvestigationResult = await self._orchestrator.investigate(incident_description, self._store)

            # Persist the full step trace BEFORE marking the investigation terminal. If we
            # committed the terminal status first, a client polling GET /investigations/{id}
            # could observe status="reported" with an incomplete step trace still being
            # written — a read-your-writes race. Steps go in first; the status flip is the
            # last write, so a terminal status is a reliable signal that the full trace exists.
            for sequence, step in enumerate(result.all_steps):
                db_step = AgentTraceStep(
                    investigation_id=investigation.id,
                    sequence=sequence,
                    agent_name=step.agent_name,
                    step_type=step.step_type,
                    content=step.content,
                    tool_name=step.tool_name,
                    tool_arguments=step.tool_arguments,
                    tool_result=step.tool_result,
                )
                db.add(db_step)
                db.commit()

                await self._broadcaster.publish(
                    InvestigationEvent(
                        event_type="investigation.step",
                        investigation_id=investigation_id,
                        payload={
                            "sequence": sequence,
                            "agent_name": step.agent_name,
                            "step_type": step.step_type,
                            "content": step.content,
                            "tool_name": step.tool_name,
                            "tool_arguments": step.tool_arguments,
                            "tool_result": step.tool_result,
                        },
                    )
                )
                await asyncio.sleep(_STEP_REPLAY_DELAY_SECONDS)

            investigation.status = result.final_state.value
            investigation.hypothesis = result.hypothesis
            investigation.skeptic_verdict = result.skeptic_verdict
            investigation.root_cause_report = result.root_cause_report
            investigation.guardrail_snapshot = result.guardrail_snapshot
            investigation.error = result.error
            investigation.duration_seconds = result.duration_seconds
            investigation.completed_at = datetime.now(timezone.utc)
            db.commit()

            terminal_event = {
                "reported": "investigation.completed",
                "aborted_guardrail": "investigation.aborted",
                "failed": "investigation.failed",
            }.get(result.final_state.value, "investigation.completed")

            await self._broadcaster.publish(
                InvestigationEvent(
                    event_type=terminal_event,
                    investigation_id=investigation_id,
                    payload={"status": result.final_state.value, "error": result.error},
                )
            )

        except Exception as exc:  # noqa: BLE001 — background task: must never raise past this point
            logger.exception("Investigation %s crashed unexpectedly.", investigation_id)
            db.rollback()
            investigation = db.get(Investigation, uuid.UUID(investigation_id))
            if investigation is not None:
                investigation.status = "failed"
                investigation.error = f"Unhandled error: {exc}"
                investigation.completed_at = datetime.now(timezone.utc)
                db.commit()
            await self._broadcaster.publish(
                InvestigationEvent(
                    event_type="investigation.failed",
                    investigation_id=investigation_id,
                    payload={"status": "failed", "error": str(exc)},
                )
            )
        finally:
            db.close()

    def get(self, investigation_id: uuid.UUID) -> Optional[Investigation]:
        return (
            self._db.query(Investigation)
            .options(selectinload(Investigation.steps))
            .filter(Investigation.id == investigation_id)
            .first()
        )

    def list_for_incident(self, incident_id: uuid.UUID) -> List[Investigation]:
        return (
            self._db.query(Investigation)
            .filter(Investigation.incident_id == incident_id)
            .order_by(Investigation.created_at.desc())
            .all()
        )
