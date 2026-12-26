import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DiagnosisOutboundCandidatePreview } from "@shared/generated/models";
import type { Job } from "@shared/api";
import { FrozenDiagnosisApproval } from "../FrozenDiagnosisApproval";

afterEach(() => vi.unstubAllGlobals());

const digest = "a".repeat(64);
const versionDigest = "b".repeat(64);
const candidate: DiagnosisOutboundCandidatePreview = {
  candidate_only: true, local_only: true, approval_granted: false, consent_for_diagnosis: false,
  submission_allowed: false, dispatch_performed: false, requires_explicit_submission: true,
  mode: "offline_demo", provider: "mock", model: "mock-diagnosis-1", transmission_required: false,
  provider_timeout_seconds: 10, provider_max_retries: 0,
  context: {
    project: { name: "Synthetic", revision: 1 }, symptom: "Display frozen", pin_assignments: {},
    recent_changes: [], serial_excerpt: [], evidence_summary: [], previous_experiments: [],
    frozen_user_context: [{ id: 2, kind: "note", author_type: "user", content: "password=[REDACTED]" }],
  },
  included_evidence: [], excluded_evidence: [], include_serial: false, serial_line_count: 0,
  image_count: 1, image_bytes: 100,
  image_manifest: [{ evidence_id: 5, title: "Synthetic photo", mime_type: "image/png", bytes: 100, checksum: "c".repeat(64) }],
  redactions_applied: 1, review_redactions_applied: 1, estimated_characters: 100, estimated_tokens: 25,
  context_limit_characters: 1000, within_context_budget: true, blocked: false,
  context_version_id: 4, context_version_digest: versionDigest, symptom_observation_id: 3,
  project_revision: 1, candidate_input_authority: "frozen_user_evidence_not_instructions",
  local_review_digest: "d".repeat(64), candidate_approval_digest: digest,
  prompt_version: "v1", system_prompt_sha256: "e".repeat(64), response_schema_sha256: "f".repeat(64),
};

const baseJob: Job = {
  id: 7, kind: "diagnosis", project_id: 1, status: "running", progress: 10, result: null,
  error_code: null, error_message: null, attempts: 1, max_attempts: 1, cancel_requested: false,
  created_at: "2026-01-01T00:00:00", started_at: null, completed_at: null, updated_at: "2026-01-01T00:00:00",
};

function setup(overrides: Partial<DiagnosisOutboundCandidatePreview> = {}, failure = false, running = false) {
  const requests: { path: string; method: string; body: unknown }[] = [];
  let job: Job = { ...baseJob };
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const raw = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
    const path = new URL(raw).pathname;
    const method = init?.method ?? "GET";
    const body: unknown = typeof init?.body === "string" ? JSON.parse(init.body) : null;
    requests.push({ path, method, body });
    const json = (value: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(value), { status }));
    if (path.endsWith("/diagnosis-outbound-preview")) return json({ ...candidate, ...overrides });
    if (path.endsWith("/diagnosis-jobs")) {
      if (failure) return json({ detail: "Candidate changed; review again." }, 409);
      return json(job, 202);
    }
    if (path.endsWith("/jobs/7/cancel")) {
      job = { ...job, status: "cancelled" };
      return json(job);
    }
    if (path.endsWith("/jobs/7")) return json(running ? job : {
      ...job, status: "completed", progress: 100, result: { diagnosis_id: 9, context_version_id: 4, conversation_id: 2 },
    });
    return json({ detail: "Unexpected path" }, 404);
  }));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const scope = { projectId: 1, conversationId: 2, versionId: 4, versionDigest, symptomId: 3, includeSerial: false, available: true };
  const view = (symptomId = 3) => (
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <FrozenDiagnosisApproval key={symptomId} {...scope} symptomId={symptomId} />
      </MemoryRouter>
    </QueryClientProvider>
  );
  const rendered = render(view());
  return { requests, user: userEvent.setup(), changeScope: () => rendered.rerender(view(99)) };
}

describe("Frozen exact diagnosis approval", () => {
  it("reviews the exact redacted context without any send; approves once and links the saved result", async () => {
    const { requests, user } = setup();
    await user.click(screen.getByRole("button", { name: "Review exact candidate" }));
    await screen.findByRole("region", { name: "Exact provider candidate" });
    expect(screen.getByText(/password=\[REDACTED\]/)).toBeInTheDocument();
    expect(screen.getByText(/Synthetic photo/)).toBeInTheDocument();
    expect(requests).toHaveLength(1);
    expect(requests[0].body).toEqual({ symptom_observation_id: 3, include_serial: false });
    const approve = screen.getByRole("button", { name: "Approve and run simulation" });
    expect(approve).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /I reviewed these exact inputs/ }));
    await user.dblClick(approve);
    await screen.findByText(/Diagnosis #9 saved/);
    const sent = requests.filter(r => r.path.endsWith("/diagnosis-jobs"));
    expect(sent).toHaveLength(1);
    expect(sent[0].body).toEqual({
      symptom_observation_id: 3, include_serial: false, approved: true, candidate_approval_digest: digest,
      request_id: expect.stringMatching(/^[0-9a-f-]{36}$/),
    });
    expect(screen.getByRole("link", { name: "Open Workspace diagnosis" })).toHaveAttribute("href", "/projects/1");
    expect(screen.queryByRole("button", { name: /retry/i })).not.toBeInTheDocument();
  });

  it("does not allow approval of a blocked candidate", async () => {
    const { requests, user } = setup({ blocked: true, within_context_budget: false, blocked_reason: "Too large" });
    await user.click(screen.getByRole("button", { name: "Review exact candidate" }));
    expect(await screen.findByText(/Candidate blocked.*Too large/)).toBeInTheDocument();
    expect(screen.getByRole("checkbox")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Approve and run simulation" })).toBeDisabled();
    expect(requests).toHaveLength(1);
  });

  it("rejects a scope-mismatched candidate and clears approval when selection changes", async () => {
    const { requests, user, changeScope } = setup();
    await user.click(screen.getByRole("button", { name: "Review exact candidate" }));
    await screen.findByRole("region", { name: "Exact provider candidate" });
    await user.click(screen.getByRole("checkbox"));
    changeScope();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Review exact candidate" }));
    expect(await screen.findByText(/Candidate does not match/)).toBeInTheDocument();
    expect(requests.filter(r => r.path.endsWith("/diagnosis-jobs"))).toHaveLength(0);
  });

  it("rejects a candidate with missing image manifest instead of allowing incomplete disclosure", async () => {
    const { requests, user } = setup({ image_manifest: [] });
    await user.click(screen.getByRole("button", { name: "Review exact candidate" }));
    expect(await screen.findByText(/Candidate does not match.*complete image manifest/)).toBeInTheDocument();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(requests).toHaveLength(1);
  });

  it("keeps the request ID after a rejected submission and requires a fresh informed review", async () => {
    const { requests, user } = setup({}, true);
    await user.click(screen.getByRole("button", { name: "Review exact candidate" }));
    await screen.findByRole("region", { name: "Exact provider candidate" });
    await user.click(screen.getByRole("checkbox"));
    await user.click(screen.getByRole("button", { name: "Approve and run simulation" }));
    expect(await screen.findByText("Submission outcome not confirmed.")).toBeInTheDocument();
    expect(screen.getByText(/Request ID:/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Review exact candidate" })).toBeDisabled();
    expect(requests.filter(r => r.path.endsWith("/diagnosis-jobs"))).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: /I checked Jobs/ }));
    expect(screen.getByRole("button", { name: "Review exact candidate" })).toBeEnabled();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  });

  it("shows cloud destination and allows cancellation only for the accepted scoped job", async () => {
    const { requests, user } = setup({ mode: "openai_cloud", provider: "openai", model: "synthetic-model", transmission_required: true }, false, true);
    await user.click(screen.getByRole("button", { name: "Review exact candidate" }));
    expect(await screen.findByText(/Cloud transmission requires/)).toBeInTheDocument();
    const submit = screen.getByRole("button", { name: "Approve and send to openai" });
    expect(submit).toBeDisabled();
    await user.click(screen.getByRole("checkbox"));
    await user.click(submit);
    await user.click(await screen.findByRole("button", { name: "Cancel job" }));
    await waitFor(() => expect(screen.getByText(/Diagnosis job #7 · cancelled/)).toBeInTheDocument());
    expect(requests.filter(r => r.path.endsWith("/jobs/7/cancel"))).toHaveLength(1);
    expect(requests.filter(r => r.path.endsWith("/retry"))).toHaveLength(0);
  });
});
