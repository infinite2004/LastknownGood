import { afterEach, describe, expect, it, vi } from "vitest";
import { launchToken, request, websocketProtocols } from "../client";

describe("per-launch API authentication", () => {
  afterEach(() => {
    delete window.__LKG_LAUNCH_TOKEN__;
    vi.unstubAllGlobals();
  });

  it("adds the in-memory launch token to HTTP requests", async () => {
    window.__LKG_LAUNCH_TOKEN__ = "a".repeat(64);
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ accepted: true }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await request<{ accepted: boolean }>("/boards");

    const init = fetchMock.mock.calls[0]?.[1] as RequestInit;
    expect(new Headers(init.headers).get("Authorization")).toBe(`Bearer ${"a".repeat(64)}`);
    expect(localStorage.length).toBe(0);
  });

  it("uses an authenticated WebSocket subprotocol without a query parameter", () => {
    window.__LKG_LAUNCH_TOKEN__ = "b".repeat(64);

    expect(launchToken()).toBe("b".repeat(64));
    expect(websocketProtocols()).toEqual(["lkg-auth", "b".repeat(64)]);
  });
});
