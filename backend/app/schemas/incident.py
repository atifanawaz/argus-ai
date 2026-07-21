"""Pydantic schemas for the Incident resource."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Severity = Literal["low", "medium", "high", "critical", "unknown"]
Source = Literal["manual", "alertmanager", "pagerduty", "sandbox", "webhook"]


class IncidentCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=256, description="Short human-readable incident title.")
    description: str = Field(
        ..., min_length=10,
        description="The anomaly signal handed to the orchestrator, e.g. 'checkout-api p95 latency spiked to 4200ms at 14:02 UTC'.",
    )
    source: Source = Field(default="manual")
    severity: Severity = Field(default="unknown")


class IncidentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str
    source: str
    severity: str
    created_at: datetime


class IncidentWithInvestigationId(IncidentRead):
    investigation_id: uuid.UUID
