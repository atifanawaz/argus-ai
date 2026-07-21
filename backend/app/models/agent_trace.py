"""
AgentTraceStep ORM model.

Persists every `app.agents.base.AgentStep` produced during an investigation.
This is the durable record behind both the WebSocket trace replay and the
future evaluation harness (Module 5), which needs the full step history —
not just the final report — to score whether an agent's *reasoning path*
was sound, not only whether its final answer happened to be right.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.db.types import GUID


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AgentTraceStep(Base):
    __tablename__ = "agent_trace_steps"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Preserves emission order — required to correctly replay the trace over the WebSocket
    # and to reconstruct "what did the agent know when it made this decision" during eval.
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)

    agent_name: Mapped[str] = mapped_column(String(64), nullable=False)
    step_type: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)

    tool_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    tool_arguments: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    tool_result: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    investigation: Mapped["Investigation"] = relationship("Investigation", back_populates="steps")
