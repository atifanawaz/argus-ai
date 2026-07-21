"""
Dependency injection providers.

FastAPI resolves these via `Depends(...)` in route signatures. Keeping them
centralized here (rather than scattered per-router) means every route shares
exactly one process-wide `ObservabilityStore`, one `BroadcastService`, and
one `LLMClient`, while getting a fresh request-scoped DB `Session` and
service instance per call — the correct lifetime for each.
"""
from __future__ import annotations

from typing import Generator

from fastapi import Depends
from sqlalchemy.orm import Session, sessionmaker

from app.agents.orchestrator import InvestigationOrchestrator
from app.core.llm_client import LLMClient, get_llm_client
from app.db.session import SessionLocal, get_db
from app.ingestion.store import ObservabilityStore, get_observability_store
from app.services.broadcast_service import BroadcastService, get_broadcast_service
from app.services.incident_service import IncidentService
from app.services.investigation_service import InvestigationService


def get_store() -> ObservabilityStore:
    return get_observability_store()


def get_broadcaster() -> BroadcastService:
    return get_broadcast_service()


def get_llm() -> LLMClient:
    return get_llm_client()


def get_session_factory() -> sessionmaker:
    """Returns the session factory used by background tasks that outlive a request.

    Defaults to the production `SessionLocal`. Tests override this dependency
    directly (see `tests/conftest.py`) so background-task DB writes land in
    the same isolated test database as the request-scoped session, instead
    of the real production engine.
    """
    return SessionLocal


def get_orchestrator(llm: LLMClient = Depends(get_llm)) -> InvestigationOrchestrator:
    return InvestigationOrchestrator(llm_client=llm)


def get_incident_service(db: Session = Depends(get_db)) -> IncidentService:
    return IncidentService(db)


def get_investigation_service(
    db: Session = Depends(get_db),
    orchestrator: InvestigationOrchestrator = Depends(get_orchestrator),
    store: ObservabilityStore = Depends(get_store),
    broadcaster: BroadcastService = Depends(get_broadcaster),
    session_factory: sessionmaker = Depends(get_session_factory),
) -> InvestigationService:
    return InvestigationService(
        db=db, orchestrator=orchestrator, store=store, broadcaster=broadcaster, session_factory=session_factory,
    )
