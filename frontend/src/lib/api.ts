import type { Incident, IncidentWithInvestigationId, InvestigationDetail, InvestigationSummary, Severity, IncidentSource } from "./types";

const API_BASE_URL = import.meta.env.VITE_ARGUS_API_BASE_URL ?? "http://localhost:8000";
const API_V1 = `${API_BASE_URL}/api/v1`;

export class ArgusApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public detail?: unknown,
  ) {
    super(message);
    this.name = "ArgusApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_V1}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });

  if (!response.ok) {
    let detail: unknown;
    try {
      detail = await response.json();
    } catch {
      detail = await response.text();
    }
    throw new ArgusApiError(`Argus API request failed: ${response.status} ${path}`, response.status, detail);
  }

  return response.json() as Promise<T>;
}

export interface CreateIncidentPayload {
  title: string;
  description: string;
  source: IncidentSource;
  severity: Severity;
}

export const argusApi = {
  createIncident: (payload: CreateIncidentPayload) =>
    request<IncidentWithInvestigationId>("/incidents", { method: "POST", body: JSON.stringify(payload) }),

  listIncidents: (limit = 50, offset = 0) =>
    request<Incident[]>(`/incidents?limit=${limit}&offset=${offset}`),

  getIncident: (incidentId: string) => request<Incident>(`/incidents/${incidentId}`),

  getInvestigation: (investigationId: string) =>
    request<InvestigationDetail>(`/investigations/${investigationId}`),

  listInvestigationsForIncident: (incidentId: string) =>
    request<InvestigationSummary[]>(`/investigations/by-incident/${incidentId}`),

  websocketUrl: (investigationId: string) => {
    const wsBase = API_BASE_URL.replace(/^http/, "ws");
    return `${wsBase}/api/v1/ws/investigations/${investigationId}`;
  },
};