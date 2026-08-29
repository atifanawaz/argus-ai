import clsx from "clsx";
import type { InvestigationStatus, Severity } from "../lib/types";

const STATUS_LABEL: Record<InvestigationStatus, string> = {
  pending: "Pending",
  planning: "Planning",
  gathering_evidence: "Gathering evidence",
  challenging: "Challenging hypothesis",
  synthesizing: "Synthesizing report",
  reported: "Reported",
  aborted_guardrail: "Aborted (guardrail)",
  failed: "Failed",
};

const STATUS_COLOR: Record<InvestigationStatus, string> = {
  pending: "bg-signal-neutral/15 text-signal-neutral border-signal-neutral/30",
  planning: "bg-agent-orchestrator/15 text-agent-orchestrator border-agent-orchestrator/30",
  gathering_evidence: "bg-agent-log/15 text-agent-log border-agent-log/30",
  challenging: "bg-agent-skeptic/15 text-agent-skeptic border-agent-skeptic/30",
  synthesizing: "bg-agent-synthesizer/15 text-agent-synthesizer border-agent-synthesizer/30",
  reported: "bg-signal-resolved/15 text-signal-resolved border-signal-resolved/30",
  aborted_guardrail: "bg-signal-warning/15 text-signal-warning border-signal-warning/30",
  failed: "bg-signal-critical/15 text-signal-critical border-signal-critical/30",
};

const ACTIVE_STATUSES = new Set<InvestigationStatus>(["pending", "planning", "gathering_evidence", "challenging", "synthesizing"]);

export function InvestigationStatusBadge({ status }: { status: InvestigationStatus }) {
  const isActive = ACTIVE_STATUSES.has(status);
  return (
    <span
      className={clsx(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium",
        STATUS_COLOR[status],
      )}
    >
      {isActive && <span className="h-1.5 w-1.5 rounded-full bg-current animate-pulse-slow" />}
      {STATUS_LABEL[status]}
    </span>
  );
}

const SEVERITY_COLOR: Record<Severity, string> = {
  low: "bg-signal-neutral/15 text-signal-neutral border-signal-neutral/30",
  medium: "bg-signal-warning/15 text-signal-warning border-signal-warning/30",
  high: "bg-signal-warning/15 text-signal-warning border-signal-warning/30",
  critical: "bg-signal-critical/15 text-signal-critical border-signal-critical/30",
  unknown: "bg-signal-neutral/15 text-signal-neutral border-signal-neutral/30",
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span className={clsx("inline-flex items-center rounded-full border px-2.5 py-1 text-xs font-medium uppercase tracking-wide", SEVERITY_COLOR[severity])}>
      {severity}
    </span>
  );
}