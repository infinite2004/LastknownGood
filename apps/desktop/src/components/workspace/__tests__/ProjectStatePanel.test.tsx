import { afterEach, describe, expect, it, vi } from "vitest";
import type { ReactElement } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ProjectState } from "@shared/api";
import { ProjectStatePanel } from "../ProjectStatePanel";

const originalMediaDevices = navigator.mediaDevices;

afterEach(() => {
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: originalMediaDevices });
  vi.restoreAllMocks();
});

function wrap(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

function makeState(overrides: Partial<ProjectState["project"]> = {}, extra: Partial<ProjectState> = {}): ProjectState {
  return {
    project: {
      id: 1,
      name: "Frozen E-Ink Display",
      description: null,
      status: "broken",
      workflow_state: "observing",
      board_profile_id: 1,
      board_profile: {
        id: 1,
        key: "esp32-s3",
        name: "ESP32-S3",
        manufacturer: "Espressif",
        architecture: "xtensa",
        default_baud_rate: 115200,
        voltage_level: 3.3,
        supported: true,
      },
      firmware_path: null,
      git_repository_path: null,
      active_serial_port: null,
      baud_rate: null,
      power_source: "USB 5V",
      created_at: "2026-01-01T00:00:00",
      updated_at: "2026-01-01T00:00:00",
      ...overrides,
    },
    components: [],
    pins: [
      {
        id: 1,
        project_id: 1,
        component_id: null,
        signal_name: "BUSY",
        board_pin: "GPIO 25",
        direction: "input",
        voltage: 3.3,
        notes: null,
        verified: false,
      },
    ],
    evidence_count: 2,
    latest_symptom: null,
    active_experiment: null,
    latest_diagnosis: null,
    last_checkpoint: null,
    git: null,
    serial_connected: false,
    allowed_workflow_events: [],
    ...extra,
  };
}

describe("ProjectStatePanel", () => {
  it("shows the pin map with mono pin numbers", () => {
    wrap(<ProjectStatePanel state={makeState()} />);
    expect(screen.getByText("BUSY")).toBeInTheDocument();
    expect(screen.getByText("GPIO 25")).toBeInTheDocument();
  });

  it("disables checkpoint saving unless the project is working", () => {
    wrap(<ProjectStatePanel state={makeState({ status: "broken" })} />);
    expect(screen.getByRole("button", { name: "Save checkpoint" })).toBeDisabled();
  });

  it("enables checkpoint saving when the project is working", () => {
    wrap(<ProjectStatePanel state={makeState({ status: "working" })} />);
    expect(screen.getByRole("button", { name: "Save checkpoint" })).toBeEnabled();
  });

  it("offers symptom reporting", () => {
    wrap(<ProjectStatePanel state={makeState()} />);
    expect(screen.getByRole("button", { name: /Report a symptom/i })).toBeInTheDocument();
  });

  it("offers circuit photo capture inside symptom reporting", () => {
    wrap(<ProjectStatePanel state={makeState()} />);
    fireEvent.click(screen.getByRole("button", { name: /Report a symptom/i }));
    const photo = screen.getByLabelText("Circuit photo (optional)");
    expect(photo).toHaveAttribute("type", "file");
    expect(photo).toHaveAttribute("accept", "image/jpeg,image/png,image/gif");
    expect(screen.getByRole("button", { name: "Use camera" })).toBeInTheDocument();
    expect(screen.getByText(/full board, power rails, and wire endpoints/i)).toBeInTheDocument();
    expect(screen.getByText(/Nothing is sent to a cloud AI until/i)).toBeInTheDocument();
  });

  it("stops a camera stream that resolves after the symptom form closes", async () => {
    let resolveCamera!: (stream: MediaStream) => void;
    const getUserMedia = vi.fn(() => new Promise<MediaStream>((resolve) => { resolveCamera = resolve; }));
    Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia } });
    const stop = vi.fn();
    const stream = { getTracks: () => [{ stop }] } as unknown as MediaStream;
    wrap(<ProjectStatePanel state={makeState()} />);
    fireEvent.click(screen.getByRole("button", { name: /Report a symptom/i }));
    fireEvent.click(screen.getByRole("button", { name: "Use camera" }));
    expect(getUserMedia).toHaveBeenCalledOnce();

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    resolveCamera(stream);

    await waitFor(() => expect(stop).toHaveBeenCalledOnce());
  });
});
