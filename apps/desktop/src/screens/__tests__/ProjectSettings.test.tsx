import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { ProjectSettings } from "../ProjectSettings";

const state = {
  project: { id: 1, name: "Rig", description: "Blink", power_source: "USB", board_profile_id: null, firmware_path: null, git_repository_path: null, active_serial_port: null, baud_rate: 115200 },
  components: [], pins: [],
};
afterEach(() => vi.unstubAllGlobals());
function mount(fail = false) {
  const requests: Array<{ url: string; body: Record<string, unknown> }> = [];
  vi.stubGlobal("fetch", vi.fn((url: string, options?: RequestInit) => {
    const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
    if (options?.method === "PATCH" || options?.method === "POST") {
      requests.push({ url, body: JSON.parse(options.body as string) as Record<string, unknown> });
      return Promise.resolve(fail ? json({ detail: "Directory unavailable. Relink it and retry." }, 422) : json(state.project));
    }
    return Promise.resolve(json(url.endsWith("/boards") ? [] : state));
  }));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter initialEntries={["/projects/1/settings"]}><Routes><Route path="/projects/:projectId/settings" element={<ProjectSettings />} /></Routes></MemoryRouter></QueryClientProvider>);
  return requests;
}
it("saves accessible configuration and nullable folder relinks", async () => {
  const requests = mount(); const user = userEvent.setup();
  const name = await screen.findByLabelText("Project name");
  await user.clear(name); await user.type(name, "Updated rig");
  await user.click(screen.getByRole("button", { name: "Save project configuration" }));
  expect(await screen.findByRole("status")).toHaveTextContent("Project configuration saved");
  expect(requests[0].body).toMatchObject({ name: "Updated rig", firmware_path: null, baud_rate: 115200 });
  for (const control of [...screen.getAllByRole("textbox"), ...screen.getAllByRole("combobox"), ...screen.getAllByRole("spinbutton")]) expect(control).toHaveAccessibleName();
});
it("preserves edits and explains backend validation errors", async () => {
  mount(true); const user = userEvent.setup();
  const name = await screen.findByLabelText("Project name");
  await user.clear(name); await user.type(name, "Keep my edit");
  await user.click(screen.getByRole("button", { name: "Save project configuration" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Directory unavailable");
  expect(name).toHaveValue("Keep my edit");
});
it("adds component and pin records through existing endpoints", async () => {
  const requests = mount(); const user = userEvent.setup();
  const component = await screen.findByRole("form", { name: "Add component" });
  await user.type(within(component).getByLabelText("Component type"), "Sensor");
  await user.click(within(component).getByRole("button", { name: "Add component" }));
  await waitFor(() => expect(requests.some((r) => r.url.endsWith("/components"))).toBe(true));
  const pin = screen.getByRole("form", { name: "Add pin" });
  await user.type(within(pin).getByLabelText("Signal name"), "DATA");
  await user.type(within(pin).getByLabelText("Board pin"), "18");
  await user.click(within(pin).getByRole("button", { name: "Add pin" }));
  await waitFor(() => expect(requests.some((r) => r.url.endsWith("/pins") && r.body.board_pin === "18")).toBe(true));
});

it("preserves a recorded board while profile options load and when unrelated settings are saved", async () => {
  const saved = { ...state, project: { ...state.project, board_profile_id: 2, board_profile: { id: 2, name: "ESP32-S3" } } };
  let releaseBoards: ((value: Response) => void) | undefined;
  const boardWait = new Promise<Response>((resolve) => { releaseBoards = resolve; });
  const requests: Array<Record<string, unknown>> = [];
  const json = (data: unknown) => new Response(JSON.stringify(data), { status: 200, headers: { "Content-Type": "application/json" } });
  vi.stubGlobal("fetch", vi.fn((url: string, options?: RequestInit) => {
    if (url.endsWith("/boards")) return boardWait;
    if (options?.method === "PATCH") { requests.push(JSON.parse(options.body as string)); return Promise.resolve(json(saved.project)); }
    return Promise.resolve(json(saved));
  }));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter initialEntries={["/projects/1/settings"]}><Routes><Route path="/projects/:projectId/settings" element={<ProjectSettings />} /></Routes></MemoryRouter></QueryClientProvider>);
  const selection = await screen.findByLabelText("Board");
  expect(selection).toHaveValue("2");
  releaseBoards?.(json([{ id: 2, name: "ESP32-S3" }, { id: 3, name: "Arduino Uno" }]));
  await screen.findByRole("option", { name: "Arduino Uno" });
  expect(selection).toHaveValue("2");
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "Save project configuration" }));
  await waitFor(() => expect(requests[0]?.board_profile_id).toBe(2));
});
