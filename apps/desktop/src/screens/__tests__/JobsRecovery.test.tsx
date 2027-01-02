import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Job } from "@shared/api";
import App from "../../App";
import { JobsRecovery } from "../JobsRecovery";

afterEach(() => vi.unstubAllGlobals());

function makeJob(id: number, overrides: Partial<Job> = {}): Job {
  return {
    id,
    kind: "report_export",
    project_id: 1,
    status: "queued",
    progress: 0,
    result: null,
    error_code: null,
    error_message: null,
    attempts: 0,
    max_attempts: 3,
    cancel_requested: false,
    created_at: "2026-01-02T10:00:00",
    started_at: null,
    completed_at: null,
    updated_at: "2026-01-02T10:00:00",
    ...overrides,
  };
}

function installBackend({
  jobs,
  failProjects = new Set<number>(),
}: {
  jobs: Record<number, Job[]>;
  failProjects?: Set<number>;
}) {
  const requests: Array<{ path: string; method: string }> = [];
  const store: Record<number, Job[]> = Object.fromEntries(
    Object.entries(jobs).map(([projectId, list]) => [Number(projectId), list.map((job) => ({ ...job }))]),
  );
  const allJobs = () => Object.values(store).flat();

  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const raw = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
      const path = new URL(raw, "http://localhost").pathname.replace("/api/v1", "");
      const method = init?.method ?? "GET";
      requests.push({ path, method });
      const json = (data: unknown, status = 200) =>
        Promise.resolve(new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } }));

      const listMatch = /^\/projects\/(\d+)\/jobs$/.exec(path);
      if (listMatch && method === "GET") {
        const projectId = Number(listMatch[1]);
        if (failProjects.has(projectId)) return json({ detail: "Jobs are unavailable right now." }, 503);
        return json(store[projectId] ?? []);
      }

      const stateMatch = /^\/projects\/(\d+)\/state$/.exec(path);
      if (stateMatch) {
        const projectId = Number(stateMatch[1]);
        return json({
          project: {
            id: projectId,
            name: `Project ${projectId}`,
            description: null,
            status: "working",
            workflow_state: "working",
            board_profile_id: null,
            board_profile: null,
            firmware_path: null,
            git_repository_path: null,
            active_serial_port: null,
            baud_rate: null,
            power_source: null,
            created_at: "2026-01-01T00:00:00",
            updated_at: "2026-01-01T00:00:00",
          },
          components: [],
          pins: [],
          evidence_count: 0,
          latest_symptom: null,
          active_experiment: null,
          latest_diagnosis: null,
          last_checkpoint: null,
          git: null,
          serial_connected: false,
          allowed_workflow_events: [],
        });
      }

      const actionMatch = /^\/jobs\/(\d+)\/(cancel|retry)$/.exec(path);
      if (actionMatch && method === "POST") {
        const jobId = Number(actionMatch[1]);
        const action = actionMatch[2];
        const job = allJobs().find((item) => item.id === jobId);
        if (!job) return json({ detail: "Job not found." }, 404);
        if (action === "cancel") {
          if (job.status === "running" && job.kind !== "diagnosis") {
            return json(
              {
                detail:
                  "This file operation is already writing verified data. Wait for it to finish; it cannot be safely cancelled mid-write.",
              },
              409,
            );
          }
          if (job.status === "queued" || job.status === "running") {
            job.cancel_requested = true;
            if (job.status === "queued") {
              job.status = "cancelled";
              job.progress = 0;
              job.completed_at = "2026-01-02T10:05:00";
            }
            job.updated_at = "2026-01-02T10:05:00";
          }
          return json(job);
        }
        if (job.status !== "failed" && job.status !== "cancelled") {
          return json({ detail: "Only failed or cancelled jobs can be retried." }, 409);
        }
        if (job.attempts >= job.max_attempts) {
          return json({ detail: "This job exhausted its bounded retry attempts." }, 409);
        }
        job.status = "queued";
        job.progress = 0;
        job.cancel_requested = false;
        job.error_code = null;
        job.error_message = null;
        job.completed_at = null;
        job.updated_at = "2026-01-02T10:06:00";
        return json(job);
      }

      return json({});
    }),
  );
  return { requests, store };
}

function TestRoutes() {
  const navigate = useNavigate();
  return (
    <>
      <div>
        <button
          type="button"
          onClick={() => {
            void navigate("/projects/1/jobs");
          }}
        >
          Go project 1
        </button>
        <button
          type="button"
          onClick={() => {
            void navigate("/projects/2/jobs");
          }}
        >
          Go project 2
        </button>
      </div>
      <Routes>
        <Route path="/projects/:projectId/jobs" element={<JobsRecovery />} />
      </Routes>
    </>
  );
}

function renderJobs(path = "/projects/1/jobs") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <TestRoutes />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function renderApp(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("JobsRecovery", () => {
  it("links completed frozen diagnosis to its exact project context, not a default conversation", async () => {
    installBackend({ jobs: { 1: [makeJob(1, { kind: "diagnosis", status: "completed", result: { diagnosis_id: 42, conversation_id: 99, context_version_id: 52 } }), makeJob(2, { kind: "diagnosis", status: "failed", result: { conversation_id: 100, context_version_id: 53 } })] } });
    renderJobs();
    expect(await screen.findByRole("link", { name: "Open exact saved context" })).toHaveAttribute("href", "/projects/1/assistant/conversations/99/context-versions/52");
    expect(screen.getAllByRole("link", { name: "Open exact saved context" })).toHaveLength(1);
  });

  it("shows the scoped latest 50 jobs with sanitized errors and only public reference IDs", async () => {
    const featured = makeJob(52, {
      kind: "evidence_extraction",
      project_id: 1,
      status: "failed",
      progress: 37,
      attempts: 2,
      max_attempts: 4,
      error_code: "extractor_failed",
      error_message: "Bad \u0000input\n\tfor file /private/secret-token",
      result: {
        evidence_id: 44,
        extraction_status: "partial",
        raw_output: "TOP_SECRET_PAYLOAD",
        nested: { secret: "HIDDEN" },
      },
      created_at: "2026-01-02T10:00:00",
      started_at: "2026-01-02T10:01:00",
      completed_at: "2026-01-02T10:02:00",
      updated_at: "2026-01-02T10:03:00",
    });
    const olderJobs = Array.from({ length: 51 }, (_, index) =>
      makeJob(51 - index, {
        kind: "report_export",
        project_id: 1,
        status: "completed",
        progress: 100,
        attempts: 1,
        completed_at: "2026-01-02T10:00:00",
      }),
    );
    const foreignJob = makeJob(999, {
      kind: "diagnosis",
      project_id: 2,
      status: "failed",
      error_message: "Cross-project leak",
    });
    installBackend({ jobs: { 1: [foreignJob, featured, ...olderJobs] } });
    const user = userEvent.setup();
    renderJobs();

    const featuredCard = await screen.findByRole("article", { name: "Evidence extraction job 52" });
    expect(featuredCard).toHaveTextContent("Failed");
    expect(featuredCard).toHaveTextContent("37%");
    expect(featuredCard).toHaveTextContent("2 of 4");
    expect(featuredCard).toHaveTextContent("Created");
    expect(featuredCard).toHaveTextContent("Started");
    expect(featuredCard).toHaveTextContent("Completed");
    expect(featuredCard).toHaveTextContent("Updated");
    expect(within(featuredCard).getByRole("progressbar")).toHaveAttribute("aria-valuenow", "37");
    expect(featuredCard).toHaveTextContent("Error extractor_failed: Bad input for file /private/secret-token");
    expect(featuredCard).toHaveTextContent("Evidence #44");
    expect(featuredCard).not.toHaveTextContent("TOP_SECRET_PAYLOAD");
    expect(featuredCard).not.toHaveTextContent("extraction_status");
    expect(featuredCard).not.toHaveTextContent("HIDDEN");
    expect(screen.queryByText(/Cross-project leak/)).not.toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(50);
    expect(screen.getByText("Showing 50 of 50 jobs.")).toBeInTheDocument();
    expect(screen.queryByRole("article", { name: "Report export job 1" })).not.toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Filter by status"), "failed");
    expect(screen.getAllByRole("article")).toHaveLength(1);
    expect(screen.getByText("Showing 1 of 50 jobs.")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Filter by status"), "running");
    expect(screen.getByText("No running jobs.")).toBeInTheDocument();
  });

  it("requires explicit cancellation confirmation and reports cancel_requested honestly", async () => {
    const { requests } = installBackend({
      jobs: {
        1: [
          makeJob(1, { kind: "report_export", status: "queued", progress: 0 }),
          makeJob(2, {
            kind: "diagnosis",
            status: "running",
            progress: 40,
            attempts: 1,
            started_at: "2026-01-02T10:01:00",
          }),
          makeJob(3, {
            kind: "checkpoint_archive",
            status: "running",
            progress: 60,
            attempts: 1,
            started_at: "2026-01-02T10:01:00",
          }),
        ],
      },
    });
    renderJobs();
    const user = userEvent.setup();

    const queuedCard = await screen.findByRole("article", { name: "Report export job 1" });
    await user.click(within(queuedCard).getByRole("button", { name: "Cancel job" }));
    const queuedConfirm = within(queuedCard).getByRole("group", { name: "Confirm cancel job 1" });
    expect(queuedConfirm).toHaveTextContent("It will not start");
    expect(requests.filter((request) => request.method === "POST")).toHaveLength(0);
    await user.click(within(queuedCard).getByRole("button", { name: "Keep job" }));
    expect(within(queuedCard).queryByRole("group")).not.toBeInTheDocument();

    await user.click(within(queuedCard).getByRole("button", { name: "Cancel job" }));
    await user.click(within(queuedCard).getByRole("button", { name: "Confirm cancel" }));
    await waitFor(() =>
      expect(requests.some((request) => request.path === "/jobs/1/cancel" && request.method === "POST")).toBe(true),
    );
    await waitFor(() =>
      expect(within(screen.getByRole("article", { name: "Report export job 1" })).getByText("Cancelled")).toBeInTheDocument(),
    );

    const diagnosisCard = screen.getByRole("article", { name: "Diagnosis job 2" });
    await user.click(within(diagnosisCard).getByRole("button", { name: "Cancel job" }));
    expect(within(diagnosisCard).getByRole("group", { name: "Confirm cancel job 2" })).toHaveTextContent(
      "the status stays running until the backend confirms",
    );
    await user.click(within(diagnosisCard).getByRole("button", { name: "Confirm cancel" }));
    await waitFor(() =>
      expect(requests.some((request) => request.path === "/jobs/2/cancel" && request.method === "POST")).toBe(true),
    );
    const requestedCard = screen.getByRole("article", { name: "Diagnosis job 2" });
    await waitFor(() => expect(within(requestedCard).getByText("Running")).toBeInTheDocument());
    expect(within(requestedCard).getByText("Cancellation requested")).toBeInTheDocument();
    expect(within(requestedCard).queryByText("Cancelled")).not.toBeInTheDocument();
    expect(within(requestedCard).queryByRole("button", { name: "Cancel job" })).not.toBeInTheDocument();
    expect(
      within(requestedCard).getByText(/The status remains running until the backend confirms the job has stopped/),
    ).toBeInTheDocument();

    const checkpointCard = screen.getByRole("article", { name: "Checkpoint archive job 3" });
    expect(within(checkpointCard).queryByRole("button", { name: "Cancel job" })).not.toBeInTheDocument();
    expect(within(checkpointCard).getByText(/cannot be cancelled mid-write/)).toBeInTheDocument();
  });

  it("offers local retries only when eligible and links diagnosis recovery to the workspace", async () => {
    const { requests } = installBackend({
      jobs: {
        1: [
          makeJob(10, {
            kind: "evidence_extraction",
            status: "failed",
            attempts: 1,
            max_attempts: 3,
            error_code: "job_failed",
            error_message: "Extraction failed.",
          }),
          makeJob(11, { kind: "report_export", status: "cancelled", attempts: 2, max_attempts: 3 }),
          makeJob(12, { kind: "integrity_check", status: "failed", attempts: 3, max_attempts: 3 }),
          makeJob(13, { kind: "diagnosis", status: "failed", attempts: 1, max_attempts: 3 }),
          makeJob(14, { kind: "checkpoint_archive", status: "failed", attempts: 1, max_attempts: 3 }),
          makeJob(15, { kind: "checkpoint_archive", status: "running", attempts: 1, max_attempts: 3 }),
        ],
      },
    });
    renderJobs();
    const user = userEvent.setup();

    const failedEvidence = await screen.findByRole("article", { name: "Evidence extraction job 10" });
    expect(within(failedEvidence).queryByRole("button", { name: "Cancel job" })).not.toBeInTheDocument();
    await user.click(within(failedEvidence).getByRole("button", { name: "Retry job" }));
    await waitFor(() =>
      expect(requests.some((request) => request.path === "/jobs/10/retry" && request.method === "POST")).toBe(true),
    );
    await waitFor(() =>
      expect(
        within(screen.getByRole("article", { name: "Evidence extraction job 10" })).getByText("Queued"),
      ).toBeInTheDocument(),
    );

    const cancelledReport = screen.getByRole("article", { name: "Report export job 11" });
    await user.click(within(cancelledReport).getByRole("button", { name: "Retry job" }));
    await waitFor(() =>
      expect(requests.some((request) => request.path === "/jobs/11/retry" && request.method === "POST")).toBe(true),
    );

    const exhausted = screen.getByRole("article", { name: "Integrity check job 12" });
    expect(within(exhausted).queryByRole("button", { name: "Retry job" })).not.toBeInTheDocument();
    expect(within(exhausted).getByText(/Retry attempts exhausted \(3 of 3 used\)/)).toBeInTheDocument();

    const diagnosis = screen.getByRole("article", { name: "Diagnosis job 13" });
    expect(within(diagnosis).queryByRole("button", { name: "Retry job" })).not.toBeInTheDocument();
    expect(
      within(diagnosis).getByRole("link", { name: "Review a fresh exact-context diagnosis in the workspace" }),
    ).toHaveAttribute("href", "/projects/1");

    const duplicateKind = screen.getByRole("article", { name: "Checkpoint archive job 14" });
    expect(within(duplicateKind).queryByRole("button", { name: "Retry job" })).not.toBeInTheDocument();
    expect(
      within(duplicateKind).getByText(/Retry unavailable while another checkpoint archive job is queued or running/),
    ).toBeInTheDocument();
  });

  it("resets local state on project route changes without cross-project leakage", async () => {
    const { requests } = installBackend({
      jobs: {
        1: [
          makeJob(1, { kind: "report_export", project_id: 1, status: "queued" }),
          makeJob(2, { kind: "evidence_extraction", project_id: 1, status: "failed" }),
        ],
        2: [
          makeJob(20, {
            kind: "integrity_check",
            project_id: 2,
            status: "completed",
            progress: 100,
            attempts: 1,
            completed_at: "2026-01-02T10:00:00",
          }),
        ],
      },
    });
    renderJobs();
    const user = userEvent.setup();

    const jobOne = await screen.findByRole("article", { name: "Report export job 1" });
    await user.selectOptions(screen.getByLabelText("Filter by status"), "queued");
    expect(screen.queryByRole("article", { name: "Evidence extraction job 2" })).not.toBeInTheDocument();
    await user.click(within(jobOne).getByRole("button", { name: "Cancel job" }));
    expect(within(jobOne).getByRole("group", { name: "Confirm cancel job 1" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Go project 2" }));
    expect(await screen.findByRole("article", { name: "Integrity check job 20" })).toHaveTextContent("Completed");
    expect(screen.queryByRole("article", { name: "Report export job 1" })).not.toBeInTheDocument();
    expect(screen.queryByRole("article", { name: "Evidence extraction job 2" })).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Confirm cancel job 1" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Filter by status")).toHaveValue("all");
    expect(requests.some((request) => request.method === "POST")).toBe(false);

    await user.click(screen.getByRole("button", { name: "Go project 1" }));
    const jobOneAgain = await screen.findByRole("article", { name: "Report export job 1" });
    expect(await screen.findByRole("article", { name: "Evidence extraction job 2" })).toBeInTheDocument();
    expect(screen.getByLabelText("Filter by status")).toHaveValue("all");
    expect(within(jobOneAgain).queryByRole("group")).not.toBeInTheDocument();
  });

  it("shows loading, recoverable load errors, and empty states", async () => {
    const failProjects = new Set([1]);
    installBackend({ jobs: { 1: [] }, failProjects });
    renderJobs();
    const user = userEvent.setup();

    expect(screen.getByText("Loading jobs…")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not load jobs. Jobs are unavailable right now.",
    );

    failProjects.delete(1);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("No jobs for this project yet.")).toBeInTheDocument();
  });

  it("registers the project jobs route and navigation link", async () => {
    installBackend({
      jobs: { 1: [makeJob(1, { kind: "evidence_extraction", status: "running", progress: 25 })] },
    });
    renderApp("/projects/1/jobs");

    expect(await screen.findByRole("heading", { name: "Jobs & Recovery" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Primary" });
    const link = within(nav).getByRole("link", { name: "Jobs & Recovery" });
    expect(link).toHaveAttribute("href", "/projects/1/jobs");
    expect(link).toHaveClass("active");
    expect(await screen.findByRole("article", { name: "Evidence extraction job 1" })).toBeInTheDocument();
  });
});
