"""Incident service layer.

Route handlers never touch the ORM or Session directly beyond what dependency
injection hands them — all persistence logic for incidents lives here, which
keeps `api/v1/incidents.py` a thin HTTP-shape-only layer and makes this logic
independently unit-testable without spinning up FastAPI at all.
"""
from __future__ import annotations

import uuid
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.incident import Incident
from app.schemas.incident import IncidentCreate


class IncidentService:
    def __init__(self, db: Session):
        self._db = db

    def create(self, payload: IncidentCreate) -> Incident:
        incident = Incident(
            title=payload.title,
            description=payload.description,
            source=payload.source,
            severity=payload.severity,
        )
        self._db.add(incident)
        self._db.commit()
        self._db.refresh(incident)
        return incident

    def get(self, incident_id: uuid.UUID) -> Optional[Incident]:
        return self._db.get(Incident, incident_id)

    def list(self, limit: int = 50, offset: int = 0) -> List[Incident]:
        return (
            self._db.query(Incident)
            .order_by(Incident.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
