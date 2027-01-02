import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import type { Evidence } from "@shared/api";
import { EvidenceTab } from "../EvidenceTab";
import { TimelinePanel } from "../TimelinePanel";
import { useUiStore } from "../../../stores/ui";

const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
const base: Evidence = { id: 7, project_id: 1, type: "notes", title: "Synthetic note", file_path: "/fake/note.txt", checksum: "a".repeat(64), mime_type: "text/plain", source: "user", include_in_ai_context: false, extraction_status: "complete", extraction_metadata: {}, extracted_text: "Synthetic local text", created_at: "2026-01-01", deleted_at: null };
function renderRail(initial: Evidence[] = []) {
  const records = [...initial];
  const writes: Array<{ method: string; path: string; data: unknown }> = [];
  useUiStore.setState({ projectScope: 1, selectedEvidenceId: null });
  vi.stubGlobal("fetch", vi.fn((url: string, opts?: RequestInit) => {
    const path = new URL(url).pathname.replace("/api/v1", "");
    const method = opts?.method ?? "GET";
    if (path === "/settings/evidence-limits") return Promise.resolve(json({ max_bytes: 100, extensions: [".txt", ".png"] }));
    if (path.endsWith("/jobs")) return Promise.resolve(json([{ id: 80, project_id: 1, kind: "diagnosis", status: "failed" }, { id: 81, project_id: 1, kind: "evidence_extraction", evidence_id: 8, status: "failed", attempts: 1, max_attempts: 3, error_message: "Unsupported contents." }]));
    if (path === "/projects/1/evidence" && method === "GET") return Promise.resolve(json(records.filter(r => !r.deleted_at)));
    if (path === "/projects/1/evidence" && method === "POST") {
      const form = opts?.body as FormData;
      writes.push({ method, path, data: form.get("include_in_ai_context") });
      const item = { ...base, id: 9, title: "Uploaded note", extraction_status: "pending", extracted_text: null };
      records.push(item); return Promise.resolve(json(item, 201));
    }
    const record = records.find(r => path === `/evidence/${r.id}`);
    if (record) {
      if (method === "GET") return Promise.resolve(json(record));
      if (method === "PATCH") {
        const body = JSON.parse(opts?.body as string) as { include_in_ai_context: boolean };
        writes.push({ method, path, data: body }); record.include_in_ai_context = body.include_in_ai_context;
        return Promise.resolve(json(record));
      }
      if (method === "DELETE") {
        writes.push({ method, path, data: null }); record.deleted_at = "2026-01-02"; record.file_path = null; record.extracted_text = null;
        return Promise.resolve(new Response(null, { status: 204 }));
      }
    }
    return Promise.resolve(json({ detail: "Not found" }, 404));
  }));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><EvidenceTab projectId={1} /></MemoryRouter></QueryClientProvider>);
  return writes;
}
afterEach(() => vi.unstubAllGlobals());
it("uses actual limits and uploads local-only, showing pending rather than ready", async () => {
  const writes = renderRail();
  const user = userEvent.setup({ applyAccept: false });
  const input = await screen.findByLabelText("Evidence file");
  await waitFor(() => expect(input).toBeEnabled());
  await user.upload(input, new File(["x"], "bad.tiff", { type: "image/tiff" }));
  expect(screen.getByRole("alert")).toHaveTextContent("Unsupported file extension");
  expect(screen.getByRole("button", { name: "Add evidence" })).toBeDisabled();
  await user.upload(input, new File(["hello"], "note.txt", { type: "text/plain" }));
  await user.click(screen.getByRole("button", { name: "Add evidence" }));
  expect(await screen.findByText("Uploaded · Processing")).toBeVisible();
  expect(writes).toEqual([{ method: "POST", path: "/projects/1/evidence", data: "false" }]);
  expect(screen.getByRole("checkbox", { name: "Available for diagnosis" })).toBeDisabled();
  expect(screen.queryByRole("button", { name: "Retry" })).toBeNull();
});
it("scopes recovery and controls; requires confirmation before local evidence removal", async () => {
  const writes = renderRail([{ ...base }, { ...base, id: 8, title: "Failed fixture", extraction_status: "failed" }]);
  const user = userEvent.setup();
  const card = await screen.findByRole("article", { name: "Evidence 7: Synthetic note" });
  const failed = screen.getByRole("article", { name: "Evidence 8: Failed fixture" });
  expect(within(failed).getByText(/Extraction job #81/)).toBeVisible();
  expect(within(failed).getByRole("checkbox")).toBeDisabled();
  expect(screen.queryByText(/diagnosis: failed/)).toBeNull();
  await user.click(within(card).getByRole("checkbox"));
  await waitFor(() => expect(writes[0]).toMatchObject({ method: "PATCH", path: "/evidence/7", data: { include_in_ai_context: true } }));
  await waitFor(() => expect(within(card).getByRole("button", { name: "Remove local evidence…" })).toBeEnabled());
  await user.click(within(card).getByRole("button", { name: "Remove local evidence…" }));
  await user.click(within(card).getByRole("button", { name: "Keep evidence" }));
  expect(writes.filter(w => w.method === "DELETE")).toHaveLength(0);
  await user.click(within(card).getByRole("button", { name: "Remove local evidence…" }));
  await user.click(within(card).getByRole("button", { name: "Confirm removal" }));
  expect(await screen.findByRole("article", { name: "Removed evidence 7" })).toHaveTextContent("Historical identity retained");
  expect(writes.filter(w => w.method === "DELETE")).toHaveLength(1);
});
it("renders newest timeline first and only stable project evidence references", async () => {
  const user = userEvent.setup();
  useUiStore.setState({ projectScope: 1, selectedEvidenceId: null });
  const events = [
    { id: 2, project_id: 1, event_type: "evidence_added", title: "New evidence", related_entity_type: "evidence", related_entity_id: 7, created_at: "2026-01-02" },
    { id: 1, project_id: 1, event_type: "test_completed", title: "Old test", created_at: "2026-01-01" },
    { id: 3, project_id: 2, event_type: "evidence_added", title: "Foreign evidence", related_entity_type: "evidence", related_entity_id: 9, created_at: "2026-01-02" },
  ];
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(json(events))));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><TimelinePanel projectId={1} /></MemoryRouter></QueryClientProvider>);
  await screen.findByText("New evidence");
  expect(screen.getByText("New evidence").compareDocumentPosition(screen.getByText("Old test")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(screen.queryByText("Foreign evidence")).toBeNull();
  await user.click(screen.getByRole("button", { name: "View evidence #7" }));
  expect(useUiStore.getState().selectedEvidenceId).toBe(7);
  await user.selectOptions(screen.getByLabelText("Activity filter"), "setup");
  expect(screen.getByText("No matching activity.")).toBeVisible();
});
