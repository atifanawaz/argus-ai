"""Investigation endpoints."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException

from app.dependencies import get_investigation_service
from app.schemas.investigation import InvestigationDetail, InvestigationSummary
from app.services.investigation_service import InvestigationService

router = APIRouter(prefix="/investigations", tags=["investigations"])


@router.get("/{investigation_id}", response_model=InvestigationDetail)
def get_investigation(
    investigation_id: uuid.UUID,
    investigation_service: InvestigationService = Depends(get_investigation_service),
) -> InvestigationDetail:
    investigation = investigation_service.get(investigation_id)
    if investigation is None:
        raise HTTPException(status_code=404, detail=f"Investigation {investigation_id} not found.")
    return investigation


@router.get("/by-incident/{incident_id}", response_model=list[InvestigationSummary])
def list_investigations_for_incident(
    incident_id: uuid.UUID,
    investigation_service: InvestigationService = Depends(get_investigation_service),
) -> list[InvestigationSummary]:
    return investigation_service.list_for_incident(incident_id)
