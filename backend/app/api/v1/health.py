"""
Health endpoints.

Split into liveness (is the process up at all) and readiness (can it
actually serve traffic, i.e. is the DB reachable) — the standard distinction
Kubernetes/ECS health checks expect, so a DB blip causes the orchestrator to
stop routing traffic to this instance without the process being killed and
restarted for no reason.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def liveness() -> dict:
    return {"status": "ok"}


@router.get("/ready")
def readiness(db: Session = Depends(get_db)) -> dict:
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "reachable"}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail={"status": "degraded", "database": "unreachable", "detail": str(exc)})
