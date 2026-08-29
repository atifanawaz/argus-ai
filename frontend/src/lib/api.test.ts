import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { argusApi, ArgusApiError } from "./api";

describe("argusApi.websocketUrl", () => {
  it("converts http base url to ws scheme and builds the correct path", () => {
    const url = argusApi.websocketUrl("abc-123");
    expect(url).toBe("ws://localhost:8000/api/v1/ws/investigations/abc-123");
  });
});

describe("argusApi request handling", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    globalThis.fetch = vi.fn();
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  it("resolves with parsed JSON on a successful response", async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      json: async () => [{ id: "1", title: "Test incident" }],
    });

    const result = await argusApi.listIncidents();
    expect(result).toEqual([{ id: "1", title: "Test incident" }]);
    expect(globalThis.fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/incidents?limit=50&offset=0",
      expect.objectContaining({ headers: expect.objectContaining({ "Content-Type": "application/json" }) }),
    );
  });

  it("throws ArgusApiError with status and detail on a failed response", async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: false,
      status: 404,
      json: async () => ({ error: "not_found", detail: "Incident not found." }),
    });

    await expect(argusApi.getIncident("missing-id")).rejects.toBeInstanceOf(ArgusApiError);

    try {
      await argusApi.getIncident("missing-id");
    } catch (error) {
      expect(error).toBeInstanceOf(ArgusApiError);
      expect((error as ArgusApiError).status).toBe(404);
      expect((error as ArgusApiError).detail).toEqual({ error: "not_found", detail: "Incident not found." });
    }
  });

  it("sends a POST with a JSON body when creating an incident", async () => {
    (globalThis.fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true,
      json: async () => ({ id: "1", investigation_id: "inv-1" }),
    });

    await argusApi.createIncident({
      title: "checkout-api latency spike",
      description: "p95 latency spiked to 4200ms",
      source: "manual",
      severity: "high",
    });

    expect(globalThis.fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/incidents",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          title: "checkout-api latency spike",
          description: "p95 latency spiked to 4200ms",
          source: "manual",
          severity: "high",
        }),
      }),
    );
  });
});