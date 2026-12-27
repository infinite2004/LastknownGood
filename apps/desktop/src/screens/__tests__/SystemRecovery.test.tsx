import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Job } from "@shared/api";
import { SystemRecovery } from "../SystemRecovery";

function job(id: number, patch: Partial<Job> = {}): Job {
  return { id, kind: "integrity_check", project_id: null, status: "failed", progress: 5, attempts: 1, max_attempts: 3,
    result: null, error_code: "integrity_check_interrupted", error_message: "PRIVATE_RAW_ERROR", cancel_requested: false,
    created_at: "2026-01-01T10:00:00", started_at: "2026-01-01T10:00:01", completed_at: "2026-01-01T10:00:02", updated_at: "2026-01-01T10:00:02", ...patch };
}
function backend(initial: Job[], fail = false) {
  const requests: string[] = [];
  let data = [...initial];
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url, "http://localhost").pathname;
    const method = init?.method ?? "GET";
    requests.push(`${method} ${path}`);
    if (method === "POST") {
      if (fail) return Promise.reject(new Error("Simulated transport loss"));
      const created = job(10, { status: "completed", result: { integrity: "ok" }, error_code: null });
      data = [created, ...data];
      return Promise.resolve(new Response(JSON.stringify(created), {status: 202, headers: {"Content-Type":"application/json"}}));
    }
    return Promise.resolve(new Response(JSON.stringify(data), {status: 200, headers: {"Content-Type":"application/json"}}));
  }));
  return requests;
}
function show() {
  const client = new QueryClient({defaultOptions: {queries: {retry: false}, mutations: {retry: false}}});
  return render(<QueryClientProvider client={client}><MemoryRouter><SystemRecovery/></MemoryRouter></QueryClientProvider>);
}
afterEach(() => vi.unstubAllGlobals());
describe("System recovery", () => {
  it("shows only app-wide checks and safe interrupted guidance, never raw fields or project jobs", async () => {
    const requests = backend([job(1), job(2, {project_id: 1}), job(3,{kind:"diagnosis"}), job(4,{status:"completed",result:{integrity:"ok", private:"PRIVATE_RESULT"},error_code:null})]);
    show();
    expect(await screen.findByRole("article", {name:"Database check 1"})).toHaveTextContent("not replayed");
    expect(screen.getByRole("article",{name:"Database check 4"})).toHaveTextContent("Database integrity passed");
    expect(screen.queryByRole("article",{name:"Database check 2"})).not.toBeInTheDocument();
    expect(screen.queryByRole("article",{name:"Database check 3"})).not.toBeInTheDocument();
    expect(screen.queryByText(/PRIVATE_RAW_ERROR|PRIVATE_RESULT/)).not.toBeInTheDocument();
    expect(requests).toEqual(["GET /api/v1/integrity-check-jobs"]);
  });
  it("creates a new check only after explicit button press and refreshes its persisted result", async () => {
    const requests = backend([job(1)]); show();
    const button = screen.getByRole("button",{name:"Run database integrity check"});
    await waitFor(() => expect(button).toBeEnabled());
    await userEvent.click(button);
    expect(await screen.findByRole("article",{name:"Database check 10"})).toHaveTextContent("Database integrity passed");
    expect(requests.filter(r=>r.startsWith("POST"))).toEqual(["POST /api/v1/integrity-check-jobs"]);
  });
  it("blocks new check when a global check is active", async () => {
    const requests = backend([job(1,{status:"running"})]); show();
    expect(await screen.findByText("A database check is already active.")).toBeVisible();
    expect(screen.getByRole("button",{name:"Run database integrity check"})).toBeDisabled();
    expect(requests.every(r => r.startsWith("GET"))).toBe(true);
  });
  it("requires explicit history refresh after uncertain submission without retry", async () => {
    const requests = backend([],true); show();
    const button = screen.getByRole("button",{name:"Run database integrity check"});
    await waitFor(() => expect(button).toBeEnabled());
    await userEvent.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent("Refresh history before starting another check");
    expect(button).toBeDisabled();
    expect(requests.filter(r=>r.startsWith("POST"))).toHaveLength(1);
    await userEvent.click(screen.getByRole("button",{name:"Refresh history"}));
    await waitFor(() => expect(button).toBeEnabled());
    expect(requests.filter(r=>r.startsWith("POST"))).toHaveLength(1);
  });
});
