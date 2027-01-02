import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ReactElement } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { Diagnosis, Experiment, ProjectState } from "@shared/api";
import { DiagnosisPanel } from "../DiagnosisPanel";

const { previewMock, diagnosisMock } = vi.hoisted(() => ({ previewMock: vi.fn(), diagnosisMock: vi.fn() }));

function wrap(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter>{ui}</MemoryRouter></QueryClientProvider>);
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
  visual_inspection: {
    image_evidence_ids: [],
    quality: "not_analyzed",
    board_detected: false,
    board_name: null,
    board_confidence: 0,
    peripherals: [],
    observed_connections: [],
    uncertainties: [],
    retake_guidance: [],
  },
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
  action: { version: 1, kind: "inspect_pin", project_revision: 1, target_id: 1, missing_fields: [] },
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
    allowed_workflow_events: ["diagnosis_requested"],
    ...overrides,
  };
}

vi.mock("../../../api/hooks", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../../api/hooks")>();
  return {
    ...actual,
    useDiagnosisPreview: () => ({ mutateAsync: previewMock, isPending: false }),
    useRequestDiagnosis: () => ({ mutateAsync: diagnosisMock, isPending: false }),
    useJob: () => ({ data: undefined }),
    useCancelJob: () => ({ mutate: vi.fn(), isPending: false }),
    useRetryJob: () => ({ mutate: vi.fn(), mutateAsync: vi.fn(), isPending: false }),
  };
});

describe("DiagnosisPanel", () => {
  beforeEach(() => {
    previewMock.mockReset();
    diagnosisMock.mockReset();
  });
  it("opens only the matching frozen historical diagnosis context with its expected digest", () => {
    const digest = "a".repeat(64);
    const provenance = { project_id: 1, diagnosis_id: 10, conversation_id: 99, context_version_id: 52, context_version_digest: digest, job_id: 3, reviewed_revision: 2, current_revision: 3, citations: [] };
    const view = wrap(<DiagnosisPanel state={makeState({ latest_diagnosis: diagnosis, diagnosis_provenance: provenance })}/>);
    expect(screen.getByRole("link", { name: "Open exact saved context" })).toHaveAttribute("href", `/projects/1/assistant/conversations/99/context-versions/52?digest=${digest}`);
    view.unmount();
    wrap(<DiagnosisPanel state={makeState({ latest_diagnosis: diagnosis, diagnosis_provenance: { ...provenance, project_id: 2 } })}/>);
    expect(screen.queryByRole("link", { name: "Open exact saved context" })).not.toBeInTheDocument();
  });

  it("shows an empty state before any diagnosis exists", () => {
    wrap(<DiagnosisPanel state={makeState()} />);
    expect(screen.getByText(/No diagnosis yet/i)).toBeInTheDocument();
  });

  it("requires a new symptom before diagnosing a saved checkpoint", () => {
    wrap(
      <DiagnosisPanel
        state={makeState({
          project: { ...baseProject, status: "working", workflow_state: "checkpoint_saved" },
          allowed_workflow_events: ["symptom_recorded", "marked_broken", "marked_working", "checkpoint_saved"],
        })}
      />,
    );

    expect(screen.getByText(/This project is saved as known good/i)).toBeInTheDocument();
    expect(screen.getByText(/Report a new symptom in Project state/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Review context & diagnose/i })).toBeDisabled();
  });

  it("renders ranked explanations with uncertainty and evidence", () => {
    wrap(<DiagnosisPanel state={makeState({ latest_diagnosis: diagnosis })} />);
    expect(screen.getByText(/BUSY pin mismatch/i)).toBeInTheDocument();
    expect(screen.getByText(/not calibrated probabilities/i)).toBeInTheDocument();
    expect(screen.queryByText(/78% confidence/i)).not.toBeInTheDocument();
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
    expect(screen.getByRole("button", { name: "Review observation" })).toBeInTheDocument();
  });

  it("renders the latest finished user-reported result without implying a verified measurement", () => {
    const finished = { ...experiment, status: "completed" as const, recorded_result: { outcome:"Visible label differs", notes:"No wiring changed", hypothesis_effect:"inconclusive" as const, evidence_ids:[], recorded_at:"2026-01-01T00:00:00", after_state_recorded:true } };
    wrap(<DiagnosisPanel state={makeState({ latest_diagnosis: diagnosis, latest_finished_experiment: finished })}/>);
    expect(screen.getByText("Visible label differs")).toBeVisible();
    expect(screen.getByText("Notes: No wiring changed")).toBeVisible();
    expect(screen.getByText(/not a verified electrical measurement/)).toBeVisible();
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

  it("requires explicit approval after showing exact cloud context", async () => {
    const user = userEvent.setup();
    previewMock.mockResolvedValue({
      mode: "anthropic_cloud",
      provider: "anthropic",
      model: "claude-sonnet-4-6",
      transmission_required: true,
      context: { symptom: "Display freezes", serial_excerpt: ["BUSY = HIGH"] },
      included_evidence: [],
      excluded_evidence: [],
      include_serial: true,
      serial_line_count: 1,
      redactions_applied: 0,
      estimated_characters: 72,
      estimated_tokens: 18,
      context_limit_characters: 60_000,
      within_context_budget: true,
      preview_digest: "a".repeat(64),
    });
    diagnosisMock.mockResolvedValue({ id: 99, status: "queued" });
    wrap(<DiagnosisPanel state={makeState()} />);

    await user.click(screen.getByRole("button", { name: /Review context & diagnose/i }));

    expect(await screen.findByText("Anthropic Cloud Mode")).toBeInTheDocument();
    expect(screen.getByText(/Display freezes/)).toBeInTheDocument();
    const send = screen.getByRole("button", { name: "Approve and send" });
    expect(send).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /I approve sending exactly/i }));
    expect(send).toBeEnabled();
    await user.click(send);
    expect(diagnosisMock).toHaveBeenCalledWith(
      expect.objectContaining({ approved_for_cloud: true, preview_digest: "a".repeat(64) }),
    );
  });

  it("uses the correct OpenAI brand in the cloud preview", async () => {
    const user = userEvent.setup();
    previewMock.mockResolvedValue({
      mode: "openai_cloud",
      provider: "openai",
      model: "gpt-5.6-sol",
      transmission_required: true,
      context: { symptom: "Display freezes", serial_excerpt: [] },
      included_evidence: [],
      excluded_evidence: [],
      include_serial: false,
      serial_line_count: 0,
      redactions_applied: 0,
      estimated_characters: 40,
      estimated_tokens: 10,
      context_limit_characters: 60_000,
      within_context_budget: true,
      preview_digest: "b".repeat(64),
    });
    wrap(<DiagnosisPanel state={makeState()} />);

    await user.click(screen.getByRole("button", { name: /Review context & diagnose/i }));

    expect(await screen.findByText("OpenAI Cloud Mode")).toBeInTheDocument();
    expect(screen.queryByText("Openai Cloud Mode")).not.toBeInTheDocument();
  });

  it("labels persisted mock results as simulated offline diagnosis", () => {
    wrap(<DiagnosisPanel state={makeState({ latest_diagnosis: diagnosis })} />);
    expect(screen.getByText(/Simulated offline diagnosis/i)).toBeInTheDocument();
    expect(screen.getByText(/No context was sent/i)).toBeInTheDocument();
  });
});
