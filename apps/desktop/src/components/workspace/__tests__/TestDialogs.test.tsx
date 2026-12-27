import { afterEach, describe, expect, it, vi } from "vitest";
import type { ReactElement } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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
  action: { version: 1, kind: "inspect_component", target_id: 2, project_revision: 1, missing_fields: [] },
  prerequisites: ["Disconnect board and peripheral power before inspection."],
  power_disconnected: true,
  title: "Inspect the level shifter",
  rationale: null,
  instructions: ["Power off", "Read the component label", "Do not change components or wiring"],
  allowed_changes: ["component inspection"],
  risk_level: "caution",
  requires_confirmation: true,
  expected_outcomes: [{ outcome: "Model differs from record", meaning: "Clarify before change" }],
  status: "proposed",
  started_at: null,
  completed_at: null,
  cancelled_at: null,
  created_at: "2026-01-01T00:00:00",
};

afterEach(() => vi.unstubAllGlobals());

describe("StartTestDialog", () => {
  it("disables Start until the caution checkbox is ticked", () => {
    wrap(<StartTestDialog experiment={experiment} projectId={1} onClose={() => undefined} />);
    expect(screen.getByRole("heading", { name: "Review observation" })).toHaveFocus();
    const start = screen.getByRole("button", { name: "Start test" });
    expect(start).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox"));
    expect(start).toBeEnabled();
  });

  it("renders manual prerequisites and never offers a blocked or untyped action", () => {
    const view = wrap(<StartTestDialog experiment={{ ...experiment, risk_level: "blocked" }} projectId={1} onClose={() => undefined}/>);
    expect(screen.getByRole("button", { name: "Start test" })).toBeDisabled();
    expect(screen.getByText("Disconnect board and peripheral power before inspection.")).toBeVisible();
    expect(screen.getByText(/does not operate hardware/)).toBeVisible();
    view.unmount();
    wrap(<StartTestDialog experiment={{ ...experiment, action: null }} projectId={1} onClose={() => undefined}/>);
    expect(screen.getByRole("button", { name: "Start test" })).toBeDisabled();
  });

  it("does not require confirmation for low-risk tests", () => {
    wrap(
      <StartTestDialog
        experiment={{ ...experiment, action: { version: 1, kind: "read_serial", project_revision: 1, missing_fields: [] }, power_disconnected: false, prerequisites: [], risk_level: "low", requires_confirmation: false }}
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
      target: { value: "Label differs from the recorded model." },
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
    expect(screen.getByLabelText(/Supports this explanation/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Contradicts this explanation/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Inconclusive/i)).toBeInTheDocument();
  });

  it("only cancels after explicit second confirmation", async () => {
    const onClose = vi.fn();
    wrap(
      <CompleteTestDialog experiment={{ ...experiment, status: "running" }} projectId={1} onClose={onClose} />,
    );
    const fetcher = vi.fn(() => Promise.resolve(new Response(JSON.stringify({ ...experiment, status: "cancelled" }), {status: 200, headers:{"Content-Type":"application/json"}})));
    vi.stubGlobal("fetch", fetcher);
    fireEvent.click(screen.getByRole("button", { name: "Cancel test" }));
    expect(screen.getByRole("group", { name: "Confirm cancel observation" })).toBeVisible();
    expect(fetcher).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Keep observation" }));
    expect(fetcher).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Cancel test" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm cancel" }));
    await waitFor(() => expect(onClose).toHaveBeenCalledOnce());
    expect(fetcher).toHaveBeenCalledOnce();
  });
  it("blocks duplicate result on unresolved result-required status", () => {
    wrap(<CompleteTestDialog experiment={{ ...experiment, status:"result_required" }} projectId={1} onClose={() => undefined}/>);
    expect(screen.getByRole("alert")).toHaveTextContent("Do not submit a duplicate result");
    expect(screen.getByRole("button", {name:"Record result"})).toBeDisabled();
  });
});
