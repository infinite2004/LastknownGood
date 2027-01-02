import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ProjectState, SerialConnectionState } from "@shared/api";
import { SerialMonitor } from "../SerialMonitor";
import { useUiStore } from "../../../stores/ui";

const mocks = vi.hoisted(() => ({
  connect: vi.fn(), disconnect: vi.fn(), reconnect: vi.fn(), refresh: vi.fn(),
  lines: [] as {session_id: number; timestamp: string; content: string}[],
  status: { state: "disconnected", available_actions: [], acquired_lines: 0, websocket_messages_dropped: 0, persistence_failed_lines: 0 } as unknown as SerialConnectionState,
}));
vi.mock("../../../api/hooks", () => ({
  useSerialPorts: () => ({ data: [{ device: "/dev/cu.real", is_fake: false }, { device: "FAKE-ESP32", is_fake: true }] }),
  useSerialStatus: () => ({ data: mocks.status, refetch: mocks.refresh, isError: false }),
  useSerialSessions: () => ({ data: [] }),
  useSerialConnect: () => ({ isPending: false, mutateAsync: mocks.connect }),
  useSerialDisconnect: () => ({ isPending: false, mutateAsync: mocks.disconnect }),
  useSerialReconnect: () => ({ isPending: false, mutateAsync: mocks.reconnect }),
}));
vi.mock("../../../api/serialStream", () => ({
  useSerialStream: () => ({ lines: mocks.lines, setLines: vi.fn(), transportState: "connected", serverDropped: 0, droppedPausedLines: 0 }),
}));

const project = { project: { id: 1, active_serial_port: "/dev/cu.real", baud_rate: 115200 } } as ProjectState;
function state(overrides: Partial<SerialConnectionState> = {}): SerialConnectionState {
  return { state: "disconnected", available_actions: [], acquired_lines: 0, websocket_messages_dropped: 0, persistence_failed_lines: 0, ...overrides } as SerialConnectionState;
}
beforeEach(() => {
  vi.clearAllMocks();
  mocks.status = state();
  mocks.lines = [];
  mocks.refresh.mockResolvedValue({ isError: false });
  mocks.connect.mockResolvedValue({});
  mocks.disconnect.mockResolvedValue({});
  mocks.reconnect.mockResolvedValue({});
});
afterEach(() => act(() => useUiStore.getState().resetProjectUi()));

describe("SerialMonitor selection and recovery", () => {
  it("never selects a saved or first physical device for a new connection", async () => {
    render(<SerialMonitor state={project} />);
    expect(screen.getByRole("combobox", { name: "Serial port" })).toHaveValue("");
    expect(screen.getByRole("option", {name: "Select a port…"})).toBeInTheDocument();
    expect(screen.getByRole("option", {name: "FAKE-ESP32 (simulated)"})).toBeInTheDocument();
    expect(screen.getByRole("button", {name: "Connect"})).toBeDisabled();
    fireEvent.change(screen.getByRole("combobox", {name: "Serial port"}), {target: {value: "FAKE-ESP32"}});
    fireEvent.click(screen.getByRole("button", {name: "Connect"}));
    await waitFor(() => expect(mocks.connect).toHaveBeenCalledWith({port: "FAKE-ESP32", baud_rate: 115200}));
    await waitFor(() => expect(screen.getByRole("combobox", {name: "Serial port"})).toHaveValue(""));
    expect(mocks.connect).toHaveBeenCalledTimes(1);
  });

  it("locks the authoritative port and never races a reconnecting session", async () => {
    mocks.status = state({state: "reconnecting", active_session_id: 12, selected_port: "/dev/cu.missing", baud_rate: 9600, reconnect_attempt: 2, reconnect_attempts_max: 4, available_actions: ["reconnect_now", "end_session"]});
    render(<SerialMonitor state={project} />);
    expect(screen.getByRole("combobox", {name: "Serial port"})).toHaveValue("/dev/cu.missing");
    expect(screen.getByRole("combobox", {name: "Serial port"})).toBeDisabled();
    expect(screen.getByRole("combobox", {name: "Baud rate"})).toHaveValue("9600");
    expect(screen.queryByRole("button", {name: "Connect"})).not.toBeInTheDocument();
    expect(screen.queryByRole("button", {name: "Reconnect now"})).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", {name: "Pause display"}));
    expect(screen.getByRole("button", {name: "Resume display"})).toBeInTheDocument();
    expect(mocks.disconnect).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", {name: "Disconnect"}));
    await waitFor(() => expect(mocks.disconnect).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(mocks.refresh).toHaveBeenCalled());
  });

  it("shows busy separately and requires explicit status confirmation after ambiguous request failure", async () => {
    mocks.connect.mockRejectedValueOnce(new Error("Request failed"));
    render(<SerialMonitor state={project} />);
    fireEvent.change(screen.getByRole("combobox", {name: "Serial port"}), {target: {value: "FAKE-ESP32"}});
    fireEvent.click(screen.getByRole("button", {name: "Connect"}));
    expect(await screen.findByRole("alert")).toHaveTextContent("Check connection status before retrying");
    expect(screen.getByRole("button", {name: "Connect"})).toBeDisabled();
    fireEvent.click(screen.getByRole("button", {name: "Check connection status"}));
    await waitFor(() => expect(screen.getByRole("button", {name: "Connect"})).toBeEnabled());
    expect(mocks.connect).toHaveBeenCalledTimes(1);
  });

  it("does not mix the prior session into current display and export scope", () => {
    mocks.status = state({state: "connected", active_session_id: 2, selected_port: "FAKE-ESP32", baud_rate: 115200});
    mocks.lines = [
      {session_id: 1, timestamp: "2026-12-26T00:00:00Z", content: "old session"},
      {session_id: 2, timestamp: "2026-12-26T00:01:00Z", content: "new session"},
    ];
    render(<SerialMonitor state={project} />);
    expect(screen.getByText("new session")).toBeInTheDocument();
    expect(screen.queryByText("old session")).not.toBeInTheDocument();
    expect(screen.getByText(/Export includes retained session #2/)).toBeVisible();
  });

  it("does not expose automatic recovery of an ambiguous device", () => {
    mocks.status = state({state: "error", selected_port: "/dev/cu.real", last_error_code: "SERIAL_AMBIGUOUS_DEVICE", last_error: "More than one device matches", available_actions: ["reconnect_now"], device_identity: {serial_number: "duplicate"}});
    render(<SerialMonitor state={project} />);
    expect(screen.getByRole("alert")).toHaveTextContent("More than one device matches");
    expect(screen.queryByRole("button", {name: "Reconnect now"})).not.toBeInTheDocument();
    expect(screen.getByRole("button", {name: "Connect"})).toBeDisabled();
  });
});
