import { describe, expect, it, vi } from "vitest";
import type { ReactElement } from "react";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { Diagnosis, Experiment, ProjectState } from "@shared/api";
import { DiagnosisPanel } from "../DiagnosisPanel";

function wrap(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

const baseProject = {
  id: 1,
  name: "Frozen E-Ink Display",
  description: null,
  status: "broken",
  workflow_state: "diagnosing",
  board_profile_id: 1,
  board_profile: null,
  firmware_path: null,
  git_repository_path: null,
  active_serial_port: null,
  baud_rate: null,
  power_source: null,
  created_at: "2026-01-01T00:00:00",
  updated_at: "2026-01-01T00:00:00",
} as ProjectState["project"];

const diagnosis: Diagnosis = {
  id: 10,
  project_id: 1,
  model_provider: "mock",
  model_name: "mock-diagnosis-v1",
  prompt_version: "v1",
  summary: "The BUSY line appears stuck HIGH after the first refresh.",
  status: "complete",
  created_at: "2026-01-01T00:00:00",
  hypotheses: [
    {
      id: 1,
      rank: 1,
      cause: "BUSY pin mismatch between firmware and wiring",
      confidence: 0.78,
      status: "unconfirmed",
      supporting_evidence: ["Recent change: BUSY pin changed from GPIO 26 to GPIO 25"],
      contradicting_evidence: [],
    },
  ],
  missing_information: ["Photo of the BUSY wire at the display connector"],
  warnings: [],
  input_context: null,
  proposed_experiment_id: 42,
};

const experiment: Experiment = {
  id: 42,
  project_id: 1,
  diagnosis_id: 10,
  hypothesis_id: 1,
  title: "Verify which GPIO the BUSY wire is physically connected to",
  rationale: "The firmware expects BUSY on GPIO 25.",
  instructions: ["Power off the board", "Follow the BUSY wire", "Note the GPIO number"],
  allowed_changes: ["wiring"],
  risk_level: "low",
  requires_confirmation: false,
  expected_outcomes: [{ outcome: "Wire on GPIO 26", meaning: "Hypothesis confirmed" }],
  status: "proposed",
  started_at: null,
  completed_at: null,
  cancelled_at: null,
  created_at: "2026-01-01T00:00:00",
};

function makeState(overrides: Partial<ProjectState> = {}): ProjectState {
  return {
    project: baseProject,
    components: [],
    pins: [],
    evidence_count: 0,
    latest_symptom: {
      id: 1,
      project_id: 1,
      type: "symptom",
      content: "Display freezes after first refresh",
      author_type: "user",
      related_experiment_id: null,
      created_at: "2026-01-01T00:00:00",
    },
    active_experiment: null,
    latest_diagnosis: null,
    last_checkpoint: null,
    git: null,
    serial_connected: false,
    allowed_workflow_events: [],
    ...overrides,
  };
}

vi.mock("../../../api/hooks", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../../api/hooks")>();
  return {
    ...actual,
    useRequestDiagnosis: () => ({ mutateAsync: vi.fn(), isPending: false }),
  };
});

describe("DiagnosisPanel", () => {
  it("shows an empty state before any diagnosis exists", () => {
    wrap(<DiagnosisPanel state={makeState()} />);
    expect(screen.getByText(/No diagnosis yet/i)).toBeInTheDocument();
  });

  it("renders ranked hypotheses with confidence and evidence", () => {
    wrap(<DiagnosisPanel state={makeState({ latest_diagnosis: diagnosis })} />);
    expect(screen.getByText(/BUSY pin mismatch/i)).toBeInTheDocument();
    expect(screen.getByText(/78% confidence/i)).toBeInTheDocument();
    expect(screen.getByText(/GPIO 26 to GPIO 25/i)).toBeInTheDocument();
  });

  it("renders exactly one next test with instructions and risk badge", () => {
    wrap(
      <DiagnosisPanel
        state={makeState({ latest_diagnosis: diagnosis, active_experiment: experiment })}
      />,
    );
    expect(screen.getByText("Next test")).toBeInTheDocument();
    expect(screen.getByText(/Verify which GPIO/i)).toBeInTheDocument();
    expect(screen.getByText("Low risk")).toBeInTheDocument();
    expect(screen.getByText("Power off the board")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start test" })).toBeInTheDocument();
  });

  it("shows Record result when a test is running", () => {
    wrap(
      <DiagnosisPanel
        state={makeState({
          latest_diagnosis: diagnosis,
          active_experiment: { ...experiment, status: "running" },
        })}
      />,
    );
    expect(screen.getByRole("button", { name: "Record result" })).toBeInTheDocument();
  });

  it("lists missing information the AI asked for", () => {
    wrap(<DiagnosisPanel state={makeState({ latest_diagnosis: diagnosis })} />);
    expect(screen.getByText(/Photo of the BUSY wire/i)).toBeInTheDocument();
  });
});
