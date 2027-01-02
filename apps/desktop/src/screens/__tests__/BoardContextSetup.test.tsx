import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import type { BoardProfile, ProjectState } from "@shared/api";
import { BoardContextSetup } from "../BoardContextSetup";

const board: BoardProfile = { id: 2, key: "esp32-s3", name: "ESP32-S3", manufacturer: null, architecture: null, default_baud_rate: 115200, voltage_level: 3.3, supported: true };

function makeState(id: number): ProjectState {
  return { project: { id, name: `Bench ${id}`, description: "Existing description", status: "setup", workflow_state: "project_ready", revision: 1, board_profile_id: null, board_profile: null, firmware_path: null, git_repository_path: null, active_serial_port: null, baud_rate: null, power_source: null, created_at: "2026-01-01", updated_at: "2026-01-01" }, components: [], pins: [], evidence_count: 0, latest_symptom: null, active_experiment: null, latest_diagnosis: null, last_checkpoint: null, git: null, serial_connected: false, allowed_workflow_events: [] };
}
function SwitchRoute() {
  const navigate = useNavigate();
  return <button onClick={() => { void navigate("/projects/2/setup"); }}>Switch to other bench</button>;
}
function mount(populated = false) {
  const states = { 1: makeState(1), 2: makeState(2) };
  if (populated) {
    states[1].project.board_profile_id = board.id;
    states[1].project.board_profile = board;
    states[1].project.power_source = "Existing USB";
  }
  const requests: Array<{ path: string; body: Record<string, unknown> }> = [];
  vi.stubGlobal("fetch", vi.fn((url: string, options?: RequestInit) => {
    const path = new URL(url).pathname.replace("/api/v1", "");
    const json = (data: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } }));
    if (path === "/boards") return json([board]);
    const projectId = Number(path.split("/")[2]) as 1 | 2;
    const state = states[projectId];
    if (!state) return json({ detail: "No project" }, 404);
    if (options?.method === "PATCH" || options?.method === "POST") {
      const body = JSON.parse(options.body as string) as Record<string, unknown>;
      requests.push({ path, body });
      if (state.project.revision !== body.expected_revision) return json({ detail: "Project context changed. Load the latest saved context before editing." }, 409);
      state.project.revision = (state.project.revision ?? 0) + 1;
      if (path.endsWith("/components")) {
        const item = { id: state.components.length + 1, project_id: projectId, type: String(body.type), model: body.model as string | null, quantity: Number(body.quantity), manufacturer: null, voltage: null, notes: null };
        state.components.push(item); return json(item, 201);
      }
      if (path.endsWith("/pins")) {
        const item = { id: state.pins.length + 1, project_id: projectId, signal_name: String(body.signal_name), board_pin: String(body.board_pin), verified: body.verified === true, component_id: body.component_id as number | null, direction: null, voltage: null, notes: null };
        state.pins.push(item); return json(item, 201);
      }
      if ("board_profile_id" in body) { state.project.board_profile_id = body.board_profile_id as number | null; state.project.board_profile = body.board_profile_id === board.id ? board : null; }
      if ("power_source" in body) state.project.power_source = body.power_source as string | null;
      return json(state.project);
    }
    return json(state);
  }));
  const view = render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}><MemoryRouter initialEntries={["/projects/1/setup"]}><SwitchRoute /><Routes><Route path="/projects/:projectId/setup" element={<BoardContextSetup />} /><Route path="/projects/:projectId" element={<p>Workspace opened</p>} /></Routes></MemoryRouter></QueryClientProvider>);
  return { requests, states, view };
}
afterEach(() => vi.unstubAllGlobals());

it("saves only owner-selected board/power, then local components and pins with the current revision", async () => {
  const { requests, states } = mount();
  const user = userEvent.setup();
  const select = await screen.findByLabelText("Board model");
  await screen.findByRole("option", { name: "ESP32-S3" });
  await user.selectOptions(select, "2");
  await user.type(screen.getByLabelText("Power source (owner recorded)"), "USB from laptop");
  expect(screen.getByRole("button", { name: "Continue to components" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "Save board and power" }));
  await screen.findByText("Record saved locally.");
  await waitFor(() => expect(screen.getByRole("button", { name: "Continue to components" })).toBeEnabled());
  expect(requests[0]).toEqual({ path: "/projects/1", body: { expected_revision: 1, board_profile_id: 2, power_source: "USB from laptop" } });
  await user.click(screen.getByRole("button", { name: "Continue to components" }));
  await user.type(screen.getByLabelText("Component type"), "OLED");
  await user.click(screen.getByRole("button", { name: "Save component" }));
  await waitFor(() => expect(within(screen.getByRole("list", { name: "Saved components" })).getByText("OLED")).toBeInTheDocument());
  await user.click(screen.getByRole("button", { name: "Continue to pin assignments" }));
  await user.type(screen.getByLabelText("Signal name"), "SDA");
  await user.type(screen.getByLabelText("Board pin label"), "GPIO6");
  await user.selectOptions(screen.getByLabelText("Connected component"), "1");
  await user.click(screen.getByRole("button", { name: "Save pin assignment" }));
  await waitFor(() => expect(within(screen.getByRole("list", { name: "Saved pins" })).getByText(/Unconfirmed/)).toBeInTheDocument());
  expect(requests[2].body).toEqual({ expected_revision: 3, signal_name: "SDA", board_pin: "GPIO6", component_id: 1, verified: false });
  await user.click(screen.getByRole("button", { name: "Review saved context" }));
  expect(screen.getByText("Wiring check for unconfirmed pins")).toBeInTheDocument();
  expect(states[1].project.description).toBe("Existing description");
  await user.click(screen.getByRole("link", { name: "Finish setup and open workspace" }));
  expect(screen.getByText("Workspace opened")).toBeInTheDocument();
});

it("skips existing records without writes and clears unsaved drafts on project change", async () => {
  const { requests } = mount(true);
  const user = userEvent.setup();
  expect(await screen.findByLabelText("Power source (owner recorded)")).toHaveValue("Existing USB");
  await user.click(screen.getByRole("button", { name: "Continue to components" }));
  await user.click(screen.getByRole("button", { name: "Continue to pin assignments" }));
  await user.type(screen.getByLabelText("Signal name"), "unsaved");
  await user.click(screen.getByRole("button", { name: "Switch to other bench" }));
  expect(await screen.findByRole("heading", { name: "Bench 2: guided setup" })).toBeInTheDocument();
  expect(screen.getByLabelText("Power source (owner recorded)")).toHaveValue("");
  expect(requests).toHaveLength(0);
});

it("blocks stale revision saves; requires explicit reload and retains the newer saved value", async () => {
  const { states, requests } = mount(true);
  const user = userEvent.setup();
  const power = await screen.findByLabelText("Power source (owner recorded)");
  await user.clear(power);
  await user.type(power, "Unsaved replacement");
  states[1].project.power_source = "Changed elsewhere";
  states[1].project.revision = 2;
  await user.click(screen.getByRole("button", { name: "Save board and power" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Project context changed");
  expect(power).toHaveValue("Unsaved replacement");
  expect(screen.getByRole("button", { name: "Save board and power" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "Load latest saved context" }));
  await waitFor(() => expect(power).toHaveValue("Changed elsewhere"));
  expect(requests).toHaveLength(1);
  expect(states[1].project.power_source).toBe("Changed elsewhere");
});
