import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, get } from "../client";
import { useSerialStream } from "../serialStream";
vi.mock("../client", async (load) => ({ ...await load<typeof import("../client")>(), get: vi.fn().mockResolvedValue([]), wsUrl: (path: string) => path, websocketProtocols: () => ["lkg-auth", "fixture"] }));
class Socket {
  static all: Socket[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: ((event: { code: number }) => void) | null = null;
  close = vi.fn();
  constructor(public url: string) { Socket.all.push(this); }
}
beforeEach(() => { vi.useFakeTimers(); Socket.all = []; vi.stubGlobal("WebSocket", Socket); vi.mocked(get).mockResolvedValue([]); });
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });
const emit = (socket: Socket, message: object) => socket.onmessage?.({ data: JSON.stringify(message) });
describe("project serial transport", () => {
  it("separates socket closure from device state and bounds reconnect delay", async () => {
    const view = renderHook(() => useSerialStream(1, false));
    act(() => { Socket.all[0].onopen?.(); emit(Socket.all[0], { type: "serial_status", connected: true }); });
    expect(view.result.current.connected).toBe(true);
    act(() => Socket.all[0].onclose?.({ code: 1001 }));
    expect(view.result.current.connected).toBe(false);
    expect(view.result.current.transportState).toBe("disconnected");
    await act(() => vi.advanceTimersByTimeAsync(1000)); expect(Socket.all).toHaveLength(2);
    view.unmount(); await act(() => vi.advanceTimersByTimeAsync(30000)); expect(Socket.all).toHaveLength(2);
  });
  it("clears paused buffers and ignores stale callbacks when changing projects", () => {
    const view = renderHook(({ project }) => useSerialStream(project, true), { initialProps: { project: 1 } });
    const old = Socket.all[0]; const stale = old.onmessage;
    act(() => emit(old, { type: "serial_line", session_id: 1, timestamp: "2026-12-08T00:00:00Z", content: "old" }));
    view.rerender({ project: 2 });
    act(() => stale?.({ data: JSON.stringify({ type: "serial_line", timestamp: "x", content: "stale" }) }));
    expect(view.result.current.lines).toEqual([]); expect(view.result.current.droppedPausedLines).toBe(0); expect(old.close).toHaveBeenCalled();
  });
  it("does not reconnect after explicit or handshake-masked authentication denial", async () => {
    vi.mocked(get).mockRejectedValue(new ApiError(401, "Expired"));
    const view = renderHook(() => useSerialStream(1, false));
    await act(async () => { Socket.all[0].onclose?.({ code: 1006 }); await Promise.resolve(); });
    expect(view.result.current.transportState).toBe("unauthorized");
    await act(() => vi.advanceTimersByTimeAsync(60000)); expect(Socket.all).toHaveLength(1);
  });
  it("merges persisted history and live lines without duplicating the same observation", async () => {
    vi.mocked(get).mockResolvedValueOnce([{ id: 4 }]).mockResolvedValueOnce([{ id: 1, session_id: 4, timestamp: "2026-12-08T00:00:00", content: "hello" }]);
    const view = renderHook(() => useSerialStream(1, false));
    await act(async () => { Socket.all[0].onopen?.(); await Promise.resolve(); await Promise.resolve(); });
    act(() => emit(Socket.all[0], { type: "serial_line", session_id: 4, timestamp: "2026-12-08T00:00:00+00:00", content: "hello" }));
    expect(view.result.current.lines).toHaveLength(1);
    expect(view.result.current.historyStatus).toContain("Reconciled");
  });
});
