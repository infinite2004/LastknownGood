import { describe, expect, it, vi } from "vitest";
import type { ReactElement } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { Experiment } from "@shared/api";
import { CompleteTestDialog, StartTestDialog } from "../TestDialogs";

function wrap(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

const experiment: Experiment = {
  id: 42,
  project_id: 1,
  diagnosis_id: 10,
  hypothesis_id: 1,
  title: "Swap the level shifter",
  rationale: null,
  instructions: ["Power off", "Remove shifter", "Fit replacement"],
  allowed_changes: ["components"],
  risk_level: "caution",
  requires_confirmation: true,
  expected_outcomes: [{ outcome: "Display refreshes", meaning: "Shifter was faulty" }],
  status: "proposed",
  started_at: null,
  completed_at: null,
  cancelled_at: null,
  created_at: "2026-01-01T00:00:00",
};

describe("StartTestDialog", () => {
  it("disables Start until the caution checkbox is ticked", () => {
    wrap(<StartTestDialog experiment={experiment} projectId={1} onClose={() => undefined} />);
    const start = screen.getByRole("button", { name: "Start test" });
    expect(start).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox"));
    expect(start).toBeEnabled();
  });

  it("does not require confirmation for low-risk tests", () => {
    wrap(
      <StartTestDialog
        experiment={{ ...experiment, risk_level: "low", requires_confirmation: false }}
        projectId={1}
        onClose={() => undefined}
      />,
    );
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start test" })).toBeEnabled();
  });
});

describe("CompleteTestDialog", () => {
  it("requires an outcome before the result can be recorded", () => {
    wrap(
      <CompleteTestDialog
        experiment={{ ...experiment, status: "running" }}
        projectId={1}
        onClose={() => undefined}
      />,
    );
    const record = screen.getByRole("button", { name: "Record result" });
    expect(record).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/What happened/i), {
      target: { value: "Display refreshed after the swap." },
    });
    expect(record).toBeEnabled();
  });

  it("offers the three hypothesis effects", () => {
    wrap(
      <CompleteTestDialog
        experiment={{ ...experiment, status: "running" }}
        projectId={1}
        onClose={() => undefined}
      />,
    );
    expect(screen.getByLabelText(/Supports it/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Contradicts it/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Inconclusive/i)).toBeInTheDocument();
  });

  it("dialog exposes a Cancel test action", () => {
    const onClose = vi.fn();
    wrap(
      <CompleteTestDialog experiment={{ ...experiment, status: "running" }} projectId={1} onClose={onClose} />,
    );
    expect(screen.getByRole("button", { name: "Cancel test" })).toBeInTheDocument();
  });
});
