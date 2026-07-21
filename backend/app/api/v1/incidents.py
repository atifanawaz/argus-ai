"""Incident endpoints."""
from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException

from app.dependencies import get_incident_service, get_investigation_service
from app.schemas.incident import IncidentCreate, IncidentRead, IncidentWithInvestigationId
from app.services.incident_service import IncidentService
from app.services.investigation_service import InvestigationService

logger = logging.getLogger("argus.api.incidents")

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.post("", response_model=IncidentWithInvestigationId, status_code=201)
async def create_incident(
    payload: IncidentCreate,
    incident_service: IncidentService = Depends(get_incident_service),
    investigation_service: InvestigationService = Depends(get_investigation_service),
) -> IncidentWithInvestigationId:
    """Creates an incident and immediately kicks off an autonomous investigation.

    Returns as soon as the incident and a `pending` investigation row exist —
    the agent run itself happens in a background task. Poll
    `GET /investigations/{id}` or connect to `WS /ws/investigations/{id}`
    for progress and the final report.

    Declared `async def` deliberately: `InvestigationService.start_investigation`
    calls `asyncio.create_task`, which requires a running event loop. FastAPI
    executes sync (`def`) route handlers in a worker thread with no event loop
    of its own, so this must run on the event loop thread directly.
    """
    incident = incident_service.create(payload)
    investigation = investigation_service.start_investigation(incident)

    logger.info(
        "Incident created and investigation dispatched.",
        extra={"incident_id": str(incident.id), "investigation_id": str(investigation.id)},
    )

    return IncidentWithInvestigationId(
        id=incident.id, title=incident.title, description=incident.description,
        source=incident.source, severity=incident.severity, created_at=incident.created_at,
        investigation_id=investigation.id,
    )


@router.get("", response_model=list[IncidentRead])
def list_incidents(
    limit: int = 50, offset: int = 0,
    incident_service: IncidentService = Depends(get_incident_service),
) -> list[IncidentRead]:
    return incident_service.list(limit=limit, offset=offset)


@router.get("/{incident_id}", response_model=IncidentRead)
def get_incident(
    incident_id: uuid.UUID,
    incident_service: IncidentService = Depends(get_incident_service),
) -> IncidentRead:
    incident = incident_service.get(incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found.")
    return incident
