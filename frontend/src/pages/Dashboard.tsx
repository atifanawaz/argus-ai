import { Eye } from "lucide-react";
import { IncidentForm } from "../components/IncidentForm";
import { IncidentList } from "../components/IncidentList";

export function Dashboard() {
  return (
    <div className="mx-auto max-w-5xl px-6 py-10">
      <header className="mb-8 flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-agent-orchestrator/30 bg-agent-orchestrator/10">
          <Eye className="h-5 w-5 text-agent-orchestrator" />
        </div>
        <div>
          <h1 className="font-display text-2xl font-semibold text-text">Argus</h1>
          <p className="text-sm text-text-muted">Autonomous multi-agent incident response</p>
        </div>
      </header>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[380px_1fr]">
        <IncidentForm />
        <IncidentList />
      </div>
    </div>
  );
}