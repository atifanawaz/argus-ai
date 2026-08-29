import { useEffect, useRef, useState } from "react";
import { argusApi } from "./api";
import type { AgentTraceStep, InvestigationStatus, InvestigationWsEvent } from "./types";

const TERMINAL_EVENTS = new Set(["investigation.completed", "investigation.aborted", "investigation.failed"]);

interface StreamState {
  connectionState: "connecting" | "open" | "closed" | "error";
  liveSteps: AgentTraceStep[];
  liveStatus: InvestigationStatus | null;
  errorDetail: string | null;
}

/**
 * Subscribes to `WS /api/v1/ws/investigations/{id}` and accumulates step
 * events as they arrive. Steps received here are appended to, never
 * replacing, the steps already loaded from `GET /investigations/{id}` — the
 * page that owns both concerns is responsible for merging them (see
 * `InvestigationDetail.tsx`), since only it knows which steps were already
 * loaded from the REST fetch versus arriving live.
 */
export function useInvestigationStream(investigationId: string | undefined, enabled: boolean) {
  const [state, setState] = useState<StreamState>({
    connectionState: "connecting",
    liveSteps: [],
    liveStatus: null,
    errorDetail: null,
  });
  const socketRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    if (!investigationId || !enabled) return;

    const socket = new WebSocket(argusApi.websocketUrl(investigationId));
    socketRef.current = socket;
    setState((prev) => ({ ...prev, connectionState: "connecting" }));

    socket.onopen = () => setState((prev) => ({ ...prev, connectionState: "open" }));

    socket.onmessage = (event) => {
      const message: InvestigationWsEvent = JSON.parse(event.data);

      if (message.event_type === "keepalive" || message.event_type === "investigation.replay_start") {
        return;
      }

      if (message.event_type === "error") {
        setState((prev) => ({ ...prev, connectionState: "error", errorDetail: message.detail ?? "Unknown error." }));
        return;
      }

      if (message.event_type === "investigation.step" && message.payload) {
        const step = message.payload as unknown as AgentTraceStep;
        setState((prev) => ({ ...prev, liveSteps: [...prev.liveSteps, step] }));
        return;
      }

      if (message.event_type === "investigation.started") {
        setState((prev) => ({ ...prev, liveStatus: "planning" }));
        return;
      }

      if (TERMINAL_EVENTS.has(message.event_type)) {
        const status = (message.payload?.status as InvestigationStatus) ?? "reported";
        setState((prev) => ({ ...prev, liveStatus: status }));
      }
    };

    socket.onerror = () => setState((prev) => ({ ...prev, connectionState: "error" }));
    socket.onclose = () => setState((prev) => ({ ...prev, connectionState: "closed" }));

    return () => {
      socket.close();
      socketRef.current = null;
    };
  }, [investigationId, enabled]);

  return state;
}