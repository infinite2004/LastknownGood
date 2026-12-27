import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ContextVersion } from "@shared/api";
import { FrozenSnapshot } from "../FrozenSnapshot";
import { snapshotPath } from "../../components/snapshotRoutes";

const digest = "a".repeat(64);
const record: ContextVersion = {
  id: 52, project_id: 1, conversation_id: 99, digest, created_at: "2026-01-01T10:00:00",
  snapshot: { schema_version: 1, project_id: 1, conversation_id: 99,
    messages: [{ id: 14, kind: "note", author_type: "user", content: "Original synthetic note" }],
    evidence: [{ id: 8, checksum: "b".repeat(64) }],
  },
};
const requests: Array<{ path: string; method: string }> = [];
function server(response: unknown = record, status = 200) {
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url, "http://localhost").pathname;
    requests.push({ path, method: init?.method ?? "GET" });
    return Promise.resolve(new Response(JSON.stringify(response), { status, headers: { "Content-Type": "application/json" } }));
  }));
}
function Driver() {
  const navigate = useNavigate();
  return <button onClick={() => void navigate(snapshotPath(1, 99, 53, digest))}>Go to different version</button>;
}
function renderRoute(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><Driver/><Routes>
    <Route path="/projects/:projectId/assistant/conversations/:conversationId/context-versions/:versionId" element={<FrozenSnapshot/>}/>
  </Routes></MemoryRouter></QueryClientProvider>);
}
afterEach(() => { vi.unstubAllGlobals(); requests.length = 0; });

describe("Exact frozen context route", () => {
  it("retrieves the requested version directly, even outside paginated conversations, and is read only", async () => {
    server(); renderRoute(snapshotPath(1, 99, 52, digest));
    expect(await screen.findByText("Original synthetic note")).toBeVisible();
    expect(screen.getByText("Evidence #8")).toBeVisible();
    expect(screen.getByText(digest)).toBeVisible();
    expect(screen.getByText(/not the redacted outbound diagnosis payload/)).toBeVisible();
    expect(screen.queryByRole("button", { name: /diagnos|send|approve/i })).not.toBeInTheDocument();
    expect(requests).toEqual([{path: "/api/v1/projects/1/conversations/99/context-versions/52", method: "GET"}]);
  });
  it.each([
    { title: "wrong project", data: { ...record, project_id: 2 } },
    { title: "wrong conversation", data: { ...record, conversation_id: 100 } },
    { title: "wrong nested scope", data: { ...record, snapshot: { ...record.snapshot, project_id: 2 } } },
    { title: "wrong digest", data: { ...record, digest: "c".repeat(64) } },
  ])("rejects $title rather than rendering content", async ({ data }) => {
    server(data); renderRoute(snapshotPath(1, 99, 52, digest));
    expect(await screen.findByRole("alert")).toHaveTextContent("No other snapshot has been opened");
    expect(screen.queryByText("Original synthetic note")).not.toBeInTheDocument();
  });
  it("fails closed for unavailable context and never loads a fallback", async () => {
    server({ detail: "not found" }, 404); renderRoute(snapshotPath(1, 99, 52));
    expect(await screen.findByRole("alert")).toHaveTextContent("unavailable");
    expect(requests).toHaveLength(1);
  });
  it("makes no request for an invalid ID or digest", () => {
    server(); renderRoute("/projects/1/assistant/conversations/99/context-versions/1e2?digest=wrong");
    expect(screen.getByRole("alert")).toHaveTextContent("Invalid saved-context link");
    expect(requests).toHaveLength(0);
  });
  it("clears previous content on same-project route change and rejects a stale response", async () => {
    server(); renderRoute(snapshotPath(1,99,52,digest));
    expect(await screen.findByText("Original synthetic note")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Go to different version" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("No other snapshot"));
    expect(screen.queryByText("Original synthetic note")).not.toBeInTheDocument();
    expect(requests.map(r => r.path)).toEqual(["/api/v1/projects/1/conversations/99/context-versions/52", "/api/v1/projects/1/conversations/99/context-versions/53"]);
  });
});
