import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { CaptureInbox } from "../CaptureInbox";

afterEach(() => vi.unstubAllGlobals());
function mount(failFirst = false) {
  let enabled = false; let attempts = 0; const items: Array<Record<string, unknown>> = [];
  const requests: Array<{ path: string; method: string; body?: unknown }> = [];
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: vi.fn(() => "blob:local-capture"), revokeObjectURL: vi.fn() }));
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const path = new URL(url, "http://localhost").pathname.replace("/api/v1", "");
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? JSON.parse(init.body) as Record<string, unknown> : undefined;
    requests.push({ path, method, body });
    const response = (data: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } }));
    if (path === "/capture-inbox/settings") { enabled = body?.enabled === true; return response({ enabled }); }
    if (path === "/capture-inbox/status") return response({ enabled, watch_path: null, watch_error: null, max_items: 100, max_bytes: 10485760, max_pixels: 20000000 });
    if (path === "/capture-inbox/items" && method === "POST") {
      attempts++;
      if (failFirst && attempts === 1) return response({ detail: "The transfer is incomplete. Retry." }, 422);
      items.push({ id: 1, title: "Transferred photo", width: 60, height: 100, size_bytes: 700, normalized_sha256: "a".repeat(64), status: "review", project_id: null });
      return response(items[0], 201);
    }
    if (path === "/capture-inbox/items") return response(items);
    if (path.endsWith("/content")) return Promise.resolve(new Response(new Uint8Array([255, 216, 255]), { headers: { "Content-Type": "image/jpeg" } }));
    if (path.endsWith("/attach")) { items[0].status = "imported"; items[0].project_id = 1; return response({ id: 99 }); }
    if (path === "/projects") return response([{ id: 1, name: "Fixture project" }]);
    if (path.endsWith("/observations") || path.endsWith("/experiments")) return response([]);
    return response({});
  }));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><CaptureInbox /></MemoryRouter></QueryClientProvider>);
  return requests;
}
it("requires opt-in and explicit project review without triggering diagnosis", async () => {
  const requests = mount(); const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "Enable experimental Capture Inbox" }));
  const input = await screen.findByLabelText("Choose transferred photographs");
  await user.upload(input, new File(["synthetic transport"], "glasses.jpg", { type: "image/jpeg" }));
  const attach = await screen.findByRole("button", { name: "Attach reviewed photo as evidence" });
  expect(attach).toBeDisabled();
  await user.selectOptions(screen.getByLabelText("Choose project"), "1");
  await user.click(attach);
  expect(await screen.findByText(/Attached to project evidence/)).toBeInTheDocument();
  expect(requests.find((r) => r.path.endsWith("/attach"))?.body).toMatchObject({ project_id: 1, include_in_ai_context: false });
  expect(requests.some((r) => r.path.includes("diagnos"))).toBe(false);
});
it("shows a clear failed-transfer state and retries with the retained file", async () => {
  mount(true); const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "Enable experimental Capture Inbox" }));
  await user.upload(await screen.findByLabelText("Choose transferred photographs"), new File(["synthetic"], "photo.jpg", { type: "image/jpeg" }));
  expect(await screen.findByText("The transfer is incomplete. Retry.")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Retry transfer" }));
  expect(await screen.findByRole("heading", { name: "Transferred photo" })).toBeInTheDocument();
});
it("accepts drag-and-drop through the same ingestion endpoint", async () => {
  const requests = mount(); const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "Enable experimental Capture Inbox" }));
  const input = await screen.findByLabelText("Choose transferred photographs");
  const panel = input.closest(".panel");
  expect(panel).not.toBeNull();
  fireEvent.drop(panel!, { dataTransfer: { files: [new File(["synthetic"], "drop.jpg", { type: "image/jpeg" })] } });
  await waitFor(() => expect(requests.some((r) => r.path === "/capture-inbox/items" && r.method === "POST")).toBe(true));
});
