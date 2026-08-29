/** Mirrors backend/app/schemas/incident.py */
export type Severity = "low" | "medium" | "high" | "critical" | "unknown";
export type IncidentSource = "manual" | "alertmanager" | "pagerduty" | "sandbox" | "webhook";

export interface Incident {
  id: string;
  title: string;
  description: string;
  source: IncidentSource;
  severity: Severity;
  created_at: string;
}

export interface IncidentWithInvestigationId extends Incident {
  investigation_id: string;
}

/** Mirrors backend/app/schemas/agent_trace.py */
export interface AgentTraceStep {
  id: string;
  sequence: number;
  agent_name: string;
  step_type: "reasoning" | "tool_call" | "tool_result" | "final_output" | "guardrail_stop";
  content: string;
  tool_name: string | null;
  tool_arguments: Record<string, unknown> | null;
  tool_result: Record<string, unknown> | null;
  created_at: string;
}

/** Mirrors backend/app/schemas/investigation.py */
export type InvestigationStatus =
  | "pending"
  | "planning"
  | "gathering_evidence"
  | "challenging"
  | "synthesizing"
  | "reported"
  | "aborted_guardrail"
  | "failed";

export interface RootCauseReport {
  root_cause_summary: string;
  confidence: number;
  evidence_citations: string[];
  recommended_remediation: string;
  caveats: string;
}

export interface GuardrailSnapshot {
  steps_taken: number;
  total_cost_usd: number;
  elapsed_seconds: number;
  tool_calls_by_agent: Record<string, number>;
}

export interface InvestigationSummary {
  id: string;
  incident_id: string;
  status: InvestigationStatus;
  hypothesis: string | null;
  skeptic_verdict: string | null;
  duration_seconds: number | null;
  created_at: string;
  completed_at: string | null;
}

export interface InvestigationDetail extends InvestigationSummary {
  root_cause_report: RootCauseReport | null;
  guardrail_snapshot: GuardrailSnapshot | null;
  error: string | null;
  steps: AgentTraceStep[];
}

/** Mirrors the JSON frames sent by backend/app/api/v1/websockets.py */
export interface InvestigationWsEvent {
  event_type:
    | "investigation.started"
    | "investigation.step"
    | "investigation.completed"
    | "investigation.aborted"
    | "investigation.failed"
    | "investigation.replay_start"
    | "keepalive"
    | "error";
  investigation_id?: string;
  payload?: Record<string, unknown>;
  detail?: string;
}