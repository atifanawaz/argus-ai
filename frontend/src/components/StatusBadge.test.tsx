import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { InvestigationStatusBadge, SeverityBadge } from "./StatusBadge";

describe("InvestigationStatusBadge", () => {
  it("renders the human-readable label for a status", () => {
    render(<InvestigationStatusBadge status="gathering_evidence" />);
    expect(screen.getByText("Gathering evidence")).toBeInTheDocument();
  });

  it("shows a pulsing indicator for active (non-terminal) statuses", () => {
    const { container } = render(<InvestigationStatusBadge status="planning" />);
    expect(container.querySelector(".animate-pulse-slow")).toBeTruthy();
  });

  it("does not show a pulsing indicator for terminal statuses", () => {
    const { container } = render(<InvestigationStatusBadge status="reported" />);
    expect(container.querySelector(".animate-pulse-slow")).toBeFalsy();
  });

  it("renders the aborted_guardrail label correctly", () => {
    render(<InvestigationStatusBadge status="aborted_guardrail" />);
    expect(screen.getByText("Aborted (guardrail)")).toBeInTheDocument();
  });
});

describe("SeverityBadge", () => {
  it("renders the severity text in uppercase via CSS", () => {
    render(<SeverityBadge severity="critical" />);
    expect(screen.getByText("critical")).toBeInTheDocument();
  });
});