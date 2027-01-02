import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LocalReadback } from "../LocalReadback";

class MockUtterance {
  voice: unknown;
  onend: (() => void) | null = null;
  onerror: (() => void) | null = null;
  constructor(public text: string) {}
}
const local = { localService: true, lang: "en-US", name: "Local" };
const remote = { localService: false, lang: "en-US", name: "Remote" };
function setup(voices: unknown[]) {
  const speak = vi.fn<(utterance: MockUtterance)=>void>();
  const cancel = vi.fn();
  vi.stubGlobal("speechSynthesis", { speak, cancel, getVoices: () => voices, speaking: false, pending: false });
  vi.stubGlobal("SpeechSynthesisUtterance", MockUtterance);
  return { speak, cancel };
}
afterEach(() => vi.unstubAllGlobals());
describe("local benchmark readback", () => {
  it("never speaks automatically, chooses a local voice, and stops on demand", () => {
    const { speak, cancel } = setup([remote, local]);
    render(<LocalReadback text="Check the compiler output first." />);
    expect(speak).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Read next test aloud" }));
    expect(speak).toHaveBeenCalledTimes(1);
    expect(speak.mock.calls[0][0]).toMatchObject({ text: "Check the compiler output first.", voice: local });
    expect(screen.getByRole("button", { name: "Read next test aloud" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Stop readback" }));
    expect(cancel).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: "Read next test aloud" })).not.toBeDisabled();
  });
  it("refuses remote-only voices and cancels when leaving the comparison", () => {
    const { speak, cancel } = setup([remote]);
    const first = render(<LocalReadback text="Check the compiler output first." />);
    fireEvent.click(screen.getByRole("button", { name: "Read next test aloud" }));
    expect(screen.getByRole("alert")).toHaveTextContent("No installed English local voice");
    expect(speak).not.toHaveBeenCalled();
    first.unmount();
    const second = setup([local]);
    const next = render(<LocalReadback text="Check the new receipt." />);
    fireEvent.click(screen.getByRole("button", { name: "Read next test aloud" }));
    next.unmount();
    expect(cancel).not.toHaveBeenCalled();
    expect(second.cancel).toHaveBeenCalledTimes(1);
  });
  it("uses only the narrow native operation, and stops its own playback", async () => {
    const { speak } = setup([local]);
    const invoke = vi.fn((_command: string, args: Record<string, unknown>) => Promise.resolve(args.action === "stop" ? "stopped" : "playing"));
    vi.stubGlobal("__TAURI__", { core: { invoke } });
    const view = render(<LocalReadback text="Review the compiler output." />);
    expect(invoke).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Read next test aloud" }));
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("local_benchmark_readback", { action: "start", id: expect.any(String), text: "Review the compiler output." }));
    const id = invoke.mock.calls[0][1].id;
    await waitFor(() => expect(invoke).toHaveBeenCalledWith("local_benchmark_readback", { action: "status", id }));
    view.unmount();
    expect(invoke).toHaveBeenCalledWith("local_benchmark_readback", { action: "stop", id });
    expect(speak).not.toHaveBeenCalled();
  });

});
