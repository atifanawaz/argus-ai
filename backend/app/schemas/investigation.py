"""Pydantic schemas for the Investigation resource."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict

from app.schemas.agent_trace import AgentTraceStepRead


class InvestigationSummary(BaseModel):
    """Lightweight representation used in list views — omits the full step trace."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    incident_id: uuid.UUID
    status: str
    hypothesis: Optional[str] = None
    skeptic_verdict: Optional[str] = None
    duration_seconds: Optional[float] = None
    created_at: datetime
    completed_at: Optional[datetime] = None


class InvestigationDetail(InvestigationSummary):
    """Full representation — includes the root cause report, guardrail snapshot, and step trace."""
    root_cause_report: Optional[Dict[str, Any]] = None
    guardrail_snapshot: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    steps: List[AgentTraceStepRead] = []
