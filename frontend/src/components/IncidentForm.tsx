import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, Loader2 } from "lucide-react";
import { argusApi, ArgusApiError } from "../lib/api";
import type { IncidentSource, Severity } from "../lib/types";

const SEVERITIES: Severity[] = ["low", "medium", "high", "critical"];
const SOURCES: IncidentSource[] = ["manual", "sandbox", "alertmanager", "pagerduty", "webhook"];

export function IncidentForm() {
  const navigate = useNavigate();
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [severity, setSeverity] = useState<Severity>("high");
  const [source, setSource] = useState<IncidentSource>("manual");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);

    if (description.trim().length < 10) {
      setError("Description needs at least 10 characters — give the orchestrator enough signal to plan an investigation.");
      return;
    }

    setSubmitting(true);
    try {
      const result = await argusApi.createIncident({ title, description, severity, source });
      navigate(`/investigations/${result.investigation_id}`);
    } catch (err) {
      if (err instanceof ArgusApiError) {
        setError(typeof err.detail === "string" ? err.detail : "The backend rejected this incident. Check the description length and try again.");
      } else {
        setError("Could not reach the Argus backend. Confirm it's running and reachable.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="rounded-xl border border-border bg-surface p-6">
      <h2 className="font-display text-lg font-semibold text-text">Report an incident</h2>
      <p className="mt-1 text-sm text-text-muted">
        Describe the anomaly signal. Argus dispatches its agents immediately and starts investigating.
      </p>

      <div className="mt-5 space-y-4">
        <div>
          <label htmlFor="title" className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-text-muted">
            Title
          </label>
          <input
            id="title"
            required
            minLength={3}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Checkout API latency spike"
            className="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm text-text placeholder:text-text-faint focus-visible:border-agent-orchestrator"
          />
        </div>

        <div>
          <label htmlFor="description" className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-text-muted">
            Anomaly signal
          </label>
          <textarea
            id="description"
            required
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="checkout-api p95 latency spiked to 4200ms starting at 14:02 UTC"
            className="w-full resize-none rounded-lg border border-border bg-bg px-3 py-2 font-mono text-sm text-text placeholder:text-text-faint focus-visible:border-agent-orchestrator"
          />
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div>
            <label htmlFor="severity" className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-text-muted">
              Severity
            </label>
            <select
              id="severity"
              value={severity}
              onChange={(e) => setSeverity(e.target.value as Severity)}
              className="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm text-text focus-visible:border-agent-orchestrator"
            >
              {SEVERITIES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="source" className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-text-muted">
              Source
            </label>
            <select
              id="source"
              value={source}
              onChange={(e) => setSource(e.target.value as IncidentSource)}
              className="w-full rounded-lg border border-border bg-bg px-3 py-2 text-sm text-text focus-visible:border-agent-orchestrator"
            >
              {SOURCES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>
        </div>

        {error && (
          <div className="flex items-start gap-2 rounded-lg border border-signal-critical/30 bg-signal-critical/10 px-3 py-2 text-sm text-signal-critical">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="flex w-full items-center justify-center gap-2 rounded-lg bg-agent-orchestrator px-4 py-2.5 text-sm font-medium text-bg transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
          {submitting ? "Dispatching agents…" : "Start investigation"}
        </button>
      </div>
    </form>
  );
}