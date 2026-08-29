import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Wifi, WifiOff } from "lucide-react";
import { argusApi } from "../lib/api";
import { useInvestigationStream } from "../lib/useInvestigationStream";
import type { AgentTraceStep, InvestigationDetail as InvestigationDetailType } from "../lib/types";
import { InvestigationStatusBadge } from "../components/StatusBadge";
import { AgentThoughtStream } from "../components/AgentThoughtStream";
import { GuardrailSnapshotCard, RootCauseReport } from "../components/RootCauseReport";

const TERMINAL_STATUSES = new Set(["reported", "aborted_guardrail", "failed"]);

function mergeSteps(restSteps: AgentTraceStep[], liveSteps: AgentTraceStep[]): AgentTraceStep[] {
  const bySequence = new Map<number, AgentTraceStep>();
  for (const step of restSteps) bySequence.set(step.sequence, step);
  for (const step of liveSteps) bySequence.set(step.sequence, step);
  return Array.from(bySequence.values()).sort((a, b) => a.sequence - b.sequence);
}

export function InvestigationDetail() {
  const { investigationId } = useParams<{ investigationId: string }>();
  const [investigation, setInvestigation] = useState<InvestigationDetailType | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchInvestigation = useCallback(async () => {
    if (!investigationId) return;
    const result = await argusApi.getInvestigation(investigationId);
    setInvestigation(result);
    setLoading(false);
    return result;
  }, [investigationId]);

  useEffect(() => {
    fetchInvestigation();
  }, [fetchInvestigation]);

  const isTerminal = investigation ? TERMINAL_STATUSES.has(investigation.status) : false;
  const stream = useInvestigationStream(investigationId, !isTerminal);

  // When the live stream reports a terminal status, re-fetch the full record via REST to
  // pick up the root cause report and guardrail snapshot, which only arrive in the final
  // DB write — the WS terminal event itself only carries {status, error}.
  useEffect(() => {
    if (stream.liveStatus && TERMINAL_STATUSES.has(stream.liveStatus)) {
      fetchInvestigation();
    }
  }, [stream.liveStatus, fetchInvestigation]);

  if (loading || !investigation) {
    return (
      <div className="mx-auto max-w-4xl px-6 py-10 text-sm text-text-muted">Loading investigation…</div>
    );
  }

  const mergedSteps = mergeSteps(investigation.steps, stream.liveSteps);
  const displayStatus = isTerminal ? investigation.status : stream.liveStatus ?? investigation.status;

  return (
    <div className="mx-auto max-w-4xl px-6 py-10">
      <Link to="/" className="mb-6 flex items-center gap-1.5 text-sm text-text-muted transition hover:text-text">
        <ArrowLeft className="h-4 w-4" />
        Back to dashboard
      </Link>

      <header className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="font-display text-xl font-semibold text-text">Investigation</h1>
          <p className="mt-1 font-mono text-xs text-text-faint">{investigation.id}</p>
        </div>
        <div className="flex items-center gap-3">
          {!isTerminal && (
            <span className="flex items-center gap-1.5 text-xs text-text-faint">
              {stream.connectionState === "open" ? (
                <Wifi className="h-3.5 w-3.5 text-signal-resolved" />
              ) : (
                <WifiOff className="h-3.5 w-3.5" />
              )}
              {stream.connectionState}
            </span>
          )}
          <InvestigationStatusBadge status={displayStatus} />
        </div>
      </header>

      {investigation.hypothesis && (
        <div className="mb-6 rounded-xl border border-border bg-surface px-6 py-4">
          <h3 className="mb-1 text-xs font-medium uppercase tracking-wide text-text-muted">Initial hypothesis</h3>
          <p className="text-sm text-text">{investigation.hypothesis}</p>
        </div>
      )}

      {investigation.error && (
        <div className="mb-6 rounded-xl border border-signal-critical/30 bg-signal-critical/10 px-6 py-4 text-sm text-signal-critical">
          {investigation.error}
        </div>
      )}

      <div className="mb-6">
        <AgentThoughtStream steps={mergedSteps} />
      </div>

      {investigation.root_cause_report && (
        <div className="mb-6">
          <RootCauseReport report={investigation.root_cause_report} skepticVerdict={investigation.skeptic_verdict} />
        </div>
      )}

      {investigation.guardrail_snapshot && <GuardrailSnapshotCard snapshot={investigation.guardrail_snapshot} />}
    </div>
  );
}