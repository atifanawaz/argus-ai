import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ChevronRight, Inbox, RefreshCw } from "lucide-react";
import { argusApi } from "../lib/api";
import type { Incident } from "../lib/types";
import { SeverityBadge } from "./StatusBadge";

export function IncidentList() {
  const navigate = useNavigate();
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [loading, setLoading] = useState(true);
  const [navigatingId, setNavigatingId] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    try {
      const result = await argusApi.listIncidents();
      setIncidents(result);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function openIncident(incident: Incident) {
    setNavigatingId(incident.id);
    try {
      const investigations = await argusApi.listInvestigationsForIncident(incident.id);
      if (investigations.length > 0) {
        navigate(`/investigations/${investigations[0].id}`);
      }
    } finally {
      setNavigatingId(null);
    }
  }

  return (
    <div className="rounded-xl border border-border bg-surface">
      <div className="flex items-center justify-between border-b border-border px-6 py-4">
        <h2 className="font-display text-lg font-semibold text-text">Recent incidents</h2>
        <button
          onClick={load}
          className="flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs text-text-muted transition hover:text-text"
        >
          <RefreshCw className={loading ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"} />
          Refresh
        </button>
      </div>

      {incidents.length === 0 && !loading ? (
        <div className="flex flex-col items-center gap-2 px-6 py-12 text-center">
          <Inbox className="h-8 w-8 text-text-faint" />
          <p className="text-sm text-text-muted">No incidents yet. Report one above, or trigger a sandbox fault.</p>
        </div>
      ) : (
        <ul className="divide-y divide-border-subtle">
          {incidents.map((incident) => (
            <li key={incident.id}>
              <button
                onClick={() => openIncident(incident)}
                disabled={navigatingId === incident.id}
                className="flex w-full items-center justify-between gap-4 px-6 py-4 text-left transition hover:bg-surface-elevated disabled:opacity-60"
              >
                <div className="min-w-0">
                  <p className="truncate font-medium text-text">{incident.title}</p>
                  <p className="mt-0.5 truncate font-mono text-xs text-text-muted">{incident.description}</p>
                </div>
                <div className="flex shrink-0 items-center gap-3">
                  <SeverityBadge severity={incident.severity} />
                  <ChevronRight className="h-4 w-4 text-text-faint" />
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}