"""Investigation ORM model — one autonomous investigation run against an incident."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.db.types import GUID


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Investigation(Base):
    __tablename__ = "investigations"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Mirrors app.core.state_machine.InvestigationState values as plain strings so the
    # DB layer has zero import-time coupling to the agent subsystem's enum.
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)

    hypothesis: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    skeptic_verdict: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    root_cause_report: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    guardrail_snapshot: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    duration_seconds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    incident: Mapped["Incident"] = relationship("Incident", back_populates="investigations")
    steps: Mapped[list["AgentTraceStep"]] = relationship(
        "AgentTraceStep", back_populates="investigation",
        cascade="all, delete-orphan", order_by="AgentTraceStep.sequence",
    )
