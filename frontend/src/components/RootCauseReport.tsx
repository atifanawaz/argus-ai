import clsx from "clsx";
import { CheckCircle2, DollarSign, Gauge, ShieldCheck, Timer, Wrench } from "lucide-react";
import type { GuardrailSnapshot, RootCauseReport as RootCauseReportType } from "../lib/types";

function ConfidenceBar({ confidence }: { confidence: number }) {
  const percent = Math.round(confidence * 100);
  const color = confidence >= 0.7 ? "bg-signal-resolved" : confidence >= 0.4 ? "bg-signal-warning" : "bg-signal-critical";
  return (
    <div>
      <div className="flex items-center justify-between text-xs text-text-muted">
        <span>Confidence</span>
        <span className="font-mono">{percent}%</span>
      </div>
      <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-bg">
        <div className={clsx("h-full rounded-full transition-all", color)} style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}

export function RootCauseReport({
  report,
  skepticVerdict,
}: {
  report: RootCauseReportType;
  skepticVerdict: string | null;
}) {
  return (
    <div className="rounded-xl border border-agent-synthesizer/30 bg-surface shadow-glow">
      <div className="flex items-center gap-2 border-b border-border px-6 py-4">
        <CheckCircle2 className="h-4 w-4 text-agent-synthesizer" />
        <h2 className="font-display text-lg font-semibold text-text">Root cause report</h2>
        {skepticVerdict && (
          <span className="ml-auto flex items-center gap-1.5 rounded-full border border-agent-skeptic/30 bg-agent-skeptic/10 px-2.5 py-1 text-xs font-medium text-agent-skeptic">
            <ShieldCheck className="h-3 w-3" />
            skeptic: {skepticVerdict.toLowerCase()}
          </span>
        )}
      </div>

      <div className="space-y-5 px-6 py-5">
        <div>
          <p className="text-base text-text">{report.root_cause_summary}</p>
        </div>

        <ConfidenceBar confidence={report.confidence} />

        {report.evidence_citations.length > 0 && (
          <div>
            <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-text-muted">Evidence</h3>
            <ul className="space-y-1.5">
              {report.evidence_citations.map((citation, index) => (
                <li key={index} className="flex items-start gap-2 font-mono text-xs text-text-muted">
                  <span className="mt-0.5 text-text-faint">›</span>
                  {citation}
                </li>
              ))}
            </ul>
          </div>
        )}

        <div>
          <h3 className="mb-1.5 text-xs font-medium uppercase tracking-wide text-text-muted">Recommended remediation</h3>
          <p className="rounded-lg border border-border bg-bg px-3 py-2.5 text-sm text-text">
            {report.recommended_remediation}
          </p>
        </div>

        {report.caveats && (
          <div className="rounded-lg border border-signal-warning/30 bg-signal-warning/10 px-3 py-2.5 text-sm text-signal-warning">
            {report.caveats}
          </div>
        )}
      </div>
    </div>
  );
}

export function GuardrailSnapshotCard({ snapshot }: { snapshot: GuardrailSnapshot }) {
  return (
    <div className="rounded-xl border border-border bg-surface px-6 py-4">
      <h3 className="mb-3 flex items-center gap-2 text-xs font-medium uppercase tracking-wide text-text-muted">
        <Gauge className="h-3.5 w-3.5" />
        Guardrail budget
      </h3>
      <div className="grid grid-cols-3 gap-4">
        <div>
          <div className="flex items-center gap-1.5 text-text-faint">
            <Timer className="h-3 w-3" />
            <span className="text-xs">Elapsed</span>
          </div>
          <p className="mt-1 font-mono text-sm text-text">{snapshot.elapsed_seconds.toFixed(1)}s</p>
        </div>
        <div>
          <div className="flex items-center gap-1.5 text-text-faint">
            <DollarSign className="h-3 w-3" />
            <span className="text-xs">Cost</span>
          </div>
          <p className="mt-1 font-mono text-sm text-text">${snapshot.total_cost_usd.toFixed(4)}</p>
        </div>
        <div>
          <div className="flex items-center gap-1.5 text-text-faint">
            <Wrench className="h-3 w-3" />
            <span className="text-xs">Tool calls</span>
          </div>
          <p className="mt-1 font-mono text-sm text-text">
            {Object.values(snapshot.tool_calls_by_agent).reduce((sum, n) => sum + n, 0)}
          </p>
        </div>
      </div>
    </div>
  );
}