import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { Settings } from "../Settings";

afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });
const json = (v: unknown, status = 200) => new Response(JSON.stringify(v), { status, headers: { "Content-Type": "application/json" } });
function mount() {
  let provider = "openai";
  let failDownload = true;
  const requests: Array<{ url: string; method: string }> = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, options?: RequestInit) => {
    await Promise.resolve();
    const method = options?.method ?? "GET";
    requests.push({ url, method });
    if (url.endsWith("/runtime-identity")) return json({ native_test_mode: false, build: { available: false } });
    if (url.endsWith("/ai/mode")) {
      provider = (JSON.parse(options?.body as string) as { mode: string }).mode.split("_")[0];
      return new Response(null, { status: 204 });
    }
    if (url.endsWith("/settings/ai")) return json({ provider, mode: provider + "_cloud", model: "fake-model", health: "ready", api_key: { configured: true, source: "keychain" } });
    if (url.includes("/health?")) return json({ provider, model: "fake-model", status: "ready", code: "synthetic", message: "Mock connection." });
    if (url.includes("/ai/key/")) return new Response(null, { status: 204 });
    if (url.endsWith("/data-exports")) return json({ filename: "LastKnownGood-export-fake.zip", sha256: "a".repeat(64) }, 201);
    if (url.includes("/download?")) {
      if (failDownload) { failDownload = false; return json({ detail: "Download unavailable." }, 503); }
      return new Response(new Blob(["synthetic"]), { status: 200 });
    }
    throw new Error("Unexpected request");
  }));
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: vi.fn(() => "blob:synthetic"), revokeObjectURL: vi.fn() }));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><Settings /></MemoryRouter></QueryClientProvider>);
  return requests;
}
it("clears credential draft and connection result when switching provider, and binds removal to confirmation", async () => {
  const requests = mount(); const user = userEvent.setup();
  await user.type(await screen.findByLabelText("OpenAI API key"), "synthetic-key");
  await user.click(screen.getByRole("button", { name: "Check OpenAI connection" }));
  expect(await screen.findByText("OpenAI: Connectivity check passed")).toBeVisible();
  await user.click(screen.getByRole("radio", { name: /Google Gemini Cloud Mode/ }));
  expect(await screen.findByLabelText("Gemini API key")).toHaveValue("");
  expect(screen.queryByText("OpenAI: Connectivity check passed")).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Remove Gemini key…" }));
  expect(requests.filter(r => r.method === "DELETE")).toHaveLength(0);
  await user.click(screen.getByRole("button", { name: "Keep key" }));
  expect(requests.filter(r => r.method === "DELETE")).toHaveLength(0);
  await user.click(screen.getByRole("button", { name: "Remove Gemini key…" }));
  await user.click(screen.getByRole("button", { name: "Confirm removal" }));
  await waitFor(() => expect(requests.filter(r => r.method === "DELETE").map(r => r.url)).toEqual([expect.stringContaining("/ai/key/gemini")]));
});
it("preserves generated archive for checksum-bound retry without generating another", async () => {
  const requests = mount(); const user = userEvent.setup();
  expect(screen.getByRole("button", { name: "Import full-data export…" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "Export all data" }));
  expect(await screen.findByText("Download unavailable.")).toBeVisible();
  expect(screen.getByText("Full-data backup created locally")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Retry download of same archive" }));
  expect(await screen.findByText(/Verified archive handed to the download system/)).toBeVisible();
  expect(requests.filter(r => r.method === "POST" && r.url.endsWith("/data-exports"))).toHaveLength(1);
  const downloads = requests.filter(r => r.url.includes("/download?"));
  expect(downloads).toHaveLength(2); expect(downloads[0].url).toBe(downloads[1].url);
  expect(downloads[0].url).toContain("expected_sha256=" + "a".repeat(64));
});
