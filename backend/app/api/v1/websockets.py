"""
WebSocket streaming endpoint.

Connection semantics:
  - If the investigation is already in a terminal state (reported / aborted /
    failed) when the client connects, we immediately replay the persisted
    step trace from the database and close — there is nothing "live" left
    to see.
  - Otherwise we subscribe to the investigation's broadcast channel and
    forward every event as it is published by `InvestigationService._run`,
    closing the socket once a terminal event arrives.

See the Module 2 introduction for why "live" here means real lifecycle
events plus an ordered step replay, not true per-token streaming — that
would require a callback hook in Module 1's orchestrator, which is frozen.
"""
from __future__ import annotations

import asyncio
import logging
import uuid

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from app.dependencies import get_broadcaster, get_investigation_service
from app.services.broadcast_service import BroadcastService
from app.services.investigation_service import InvestigationService

logger = logging.getLogger("argus.api.websockets")

router = APIRouter(tags=["websockets"])

_TERMINAL_EVENTS = {"investigation.completed", "investigation.aborted", "investigation.failed"}
_TERMINAL_STATUSES = {"reported", "aborted_guardrail", "failed"}


@router.websocket("/ws/investigations/{investigation_id}")
async def stream_investigation(
    websocket: WebSocket,
    investigation_id: uuid.UUID,
    broadcaster: BroadcastService = Depends(get_broadcaster),
    investigation_service: InvestigationService = Depends(get_investigation_service),
) -> None:
    await websocket.accept()

    investigation = investigation_service.get(investigation_id)
    if investigation is None:
        await websocket.send_json({"event_type": "error", "detail": "Investigation not found."})
        await websocket.close(code=4404)
        return

    if investigation.status in _TERMINAL_STATUSES:
        await _replay_persisted_steps(websocket, investigation)
        await websocket.close(code=1000)
        return

    subscriber_id, queue = await broadcaster.subscribe(str(investigation_id))
    try:
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=30)
            except asyncio.TimeoutError:
                # Idle keepalive so the connection isn't reaped by an intermediary proxy's
                # idle-timeout during long-running investigations.
                await websocket.send_json({"event_type": "keepalive"})
                continue

            await websocket.send_json({
                "event_type": event.event_type,
                "investigation_id": event.investigation_id,
                "payload": event.payload,
            })

            if event.event_type in _TERMINAL_EVENTS:
                break

    except WebSocketDisconnect:
        logger.info("Client disconnected from investigation %s stream.", investigation_id)
    finally:
        await broadcaster.unsubscribe(str(investigation_id), subscriber_id)


async def _replay_persisted_steps(websocket: WebSocket, investigation) -> None:
    await websocket.send_json({
        "event_type": "investigation.replay_start",
        "investigation_id": str(investigation.id),
        "payload": {"status": investigation.status},
    })
    for step in investigation.steps:
        await websocket.send_json({
            "event_type": "investigation.step",
            "investigation_id": str(investigation.id),
            "payload": {
                "sequence": step.sequence,
                "agent_name": step.agent_name,
                "step_type": step.step_type,
                "content": step.content,
                "tool_name": step.tool_name,
                "tool_arguments": step.tool_arguments,
                "tool_result": step.tool_result,
            },
        })
    await websocket.send_json({
        "event_type": "investigation.completed",
        "investigation_id": str(investigation.id),
        "payload": {"status": investigation.status, "error": investigation.error},
    })
