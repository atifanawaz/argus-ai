"""
In-process async pub/sub broadcaster for investigation events.

Each investigation gets its own channel, identified by investigation_id.
Any number of WebSocket connections can subscribe to a channel; the
publisher (investigation_service, running the orchestrator in a background
task) pushes events into every subscriber's queue without needing to know
who — or how many clients — are listening.

Channels retain a bounded history buffer. `POST /incidents` starts the
background investigation task immediately, and it can begin publishing
before the client's subsequent WebSocket connection finishes subscribing —
without a history buffer, those early events (notably `investigation.started`)
would be silently lost to any subscriber that connects a few milliseconds
late. On `subscribe`, we replay whatever has already been published on that
channel into the new subscriber's queue before it starts receiving live
events, so connection timing never causes missed events.

This is deliberately in-process rather than Redis-backed: for a single-node
deployment (which is what the free-tier deployment target in this repo is)
an in-memory broadcaster is simpler, has zero extra infrastructure, and is
trivially correct. `docs/ARCHITECTURE.md` documents the swap to a
Redis Pub/Sub-backed implementation of the same interface (Redis Streams
would additionally give the replay buffer for free) as the multi-node
scaling path — the API surface below is intentionally already shaped to
make that swap a drop-in replacement, not a redesign.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Deque, Dict

logger = logging.getLogger("argus.broadcast")

_MAX_HISTORY_PER_CHANNEL = 128


@dataclass
class InvestigationEvent:
    event_type: str  # "investigation.started" | "investigation.step" | "investigation.completed" | ...
    investigation_id: str
    payload: Dict[str, Any] = field(default_factory=dict)


class BroadcastService:
    def __init__(self) -> None:
        self._channels: Dict[str, Dict[uuid.UUID, "asyncio.Queue[InvestigationEvent]"]] = {}
        self._history: Dict[str, Deque[InvestigationEvent]] = {}
        self._lock = asyncio.Lock()

    async def subscribe(self, investigation_id: str) -> tuple[uuid.UUID, "asyncio.Queue[InvestigationEvent]"]:
        subscriber_id = uuid.uuid4()
        queue: "asyncio.Queue[InvestigationEvent]" = asyncio.Queue(maxsize=256)
        async with self._lock:
            self._channels.setdefault(investigation_id, {})[subscriber_id] = queue
            for past_event in self._history.get(investigation_id, ()):
                queue.put_nowait(past_event)
        return subscriber_id, queue

    async def unsubscribe(self, investigation_id: str, subscriber_id: uuid.UUID) -> None:
        async with self._lock:
            subscribers = self._channels.get(investigation_id)
            if subscribers and subscriber_id in subscribers:
                del subscribers[subscriber_id]
            if subscribers is not None and not subscribers:
                self._channels.pop(investigation_id, None)
                self._history.pop(investigation_id, None)

    async def publish(self, event: InvestigationEvent) -> None:
        async with self._lock:
            history = self._history.setdefault(event.investigation_id, deque(maxlen=_MAX_HISTORY_PER_CHANNEL))
            history.append(event)
            subscribers = list(self._channels.get(event.investigation_id, {}).values())
        for queue in subscribers:
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                logger.warning(
                    "Subscriber queue full for investigation %s — dropping event %s to avoid blocking the publisher.",
                    event.investigation_id, event.event_type,
                )


_broadcast_singleton: BroadcastService | None = None


def get_broadcast_service() -> BroadcastService:
    global _broadcast_singleton
    if _broadcast_singleton is None:
        _broadcast_singleton = BroadcastService()
    return _broadcast_singleton
