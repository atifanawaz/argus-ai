import clsx from "clsx";
import { ArrowRight, Terminal, Wrench, ShieldAlert, FileText } from "lucide-react";
import type { AgentTraceStep } from "../lib/types";

const AGENT_COLOR: Record<string, string> = {
  orchestrator: "text-agent-orchestrator border-agent-orchestrator",
  log_agent: "text-agent-log border-agent-log",
  metrics_agent: "text-agent-metrics border-agent-metrics",
  trace_agent: "text-agent-trace border-agent-trace",
  skeptic_agent: "text-agent-skeptic border-agent-skeptic",
  synthesizer_agent: "text-agent-synthesizer border-agent-synthesizer",
};

const AGENT_LABEL: Record<string, string> = {
  orchestrator: "orchestrator",
  log_agent: "log-agent",
  metrics_agent: "metrics-agent",
  trace_agent: "trace-agent",
  skeptic_agent: "skeptic",
  synthesizer_agent: "synthesizer",
};

function colorFor(agentName: string): string {
  return AGENT_COLOR[agentName] ?? "text-text-muted border-text-muted";
}

function StepIcon({ stepType }: { stepType: AgentTraceStep["step_type"] }) {
  const className = "h-3.5 w-3.5 shrink-0";
  switch (stepType) {
    case "tool_call":
      return <Wrench className={className} />;
    case "guardrail_stop":
      return <ShieldAlert className={className} />;
    case "final_output":
      return <FileText className={className} />;
    default:
      return <Terminal className={className} />;
  }
}

export function AgentThoughtStream({ steps }: { steps: AgentTraceStep[] }) {
  if (steps.length === 0) {
    return (
      <div className="flex items-center gap-2 rounded-xl border border-border bg-surface px-6 py-8 text-sm text-text-muted">
        <Terminal className="h-4 w-4 animate-pulse-slow" />
        Waiting for the orchestrator to dispatch the first agent…
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-border bg-surface">
      <div className="flex items-center gap-2 border-b border-border px-6 py-4">
        <Terminal className="h-4 w-4 text-text-muted" />
        <h2 className="font-display text-lg font-semibold text-text">Agent thought stream</h2>
      </div>

      <ol className="divide-y divide-border-subtle font-mono text-sm">
        {steps.map((step) => (
          <li
            key={step.id ?? `${step.agent_name}-${step.sequence}`}
            className={clsx("animate-slide-in border-l-2 px-6 py-3 pl-5", colorFor(step.agent_name))}
          >
            <div className="flex items-center gap-2">
              <StepIcon stepType={step.step_type} />
              <span className={clsx("font-semibold", colorFor(step.agent_name).split(" ")[0])}>
                {AGENT_LABEL[step.agent_name] ?? step.agent_name}
              </span>
              <span className="text-text-faint">·</span>
              <span className="text-text-faint">{step.step_type.replace("_", " ")}</span>
              {step.tool_name && (
                <>
                  <ArrowRight className="h-3 w-3 text-text-faint" />
                  <span className="text-text-muted">{step.tool_name}()</span>
                </>
              )}
            </div>
            <p className="mt-1.5 whitespace-pre-wrap text-text-muted">{step.content}</p>
            {step.tool_result && (
              <pre className="mt-2 overflow-x-auto rounded-lg bg-bg px-3 py-2 text-xs text-text-faint">
                {JSON.stringify(step.tool_result, null, 2)}
              </pre>
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}