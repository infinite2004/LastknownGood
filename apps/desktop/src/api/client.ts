/** HTTP client. Base URL is injected by the Tauri shell (dynamic sidecar port)
 * or defaults to the dev backend. No secrets ever live in the frontend. */

declare global {
  interface Window { __LKG_BACKEND__?: string }
}

export const BACKEND_URL: string =
  (typeof window !== "undefined" && window.__LKG_BACKEND__) || "http://127.0.0.1:8724";

export const API = `${BACKEND_URL}/api/v1`;

export class ApiError extends Error {
  constructor(public status: number, message: string, public suggestion?: string) {
    super(message);
  }
}

async function parseError(response: Response): Promise<never> {
  let detail = `Request failed (HTTP ${response.status}).`;
  let suggestion: string | undefined;
  try {
    const body = (await response.json()) as { detail?: string; suggestion?: string };
    if (body.detail) detail = body.detail;
    suggestion = body.suggestion;
  } catch {
    /* non-JSON error body */
  }
  throw new ApiError(response.status, detail, suggestion);
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, {
    headers: init?.body instanceof FormData ? undefined : { "Content-Type": "application/json" },
    ...init,
  });
  if (!response.ok) await parseError(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const get = <T>(path: string) => request<T>(path);
export const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
export const patch = <T>(path: string, body: unknown) =>
  request<T>(path, { method: "PATCH", body: JSON.stringify(body) });
export const del = (path: string) => request<void>(path, { method: "DELETE" });
export const postForm = <T>(path: string, form: FormData) => request<T>(path, { method: "POST", body: form });

export function wsUrl(path: string): string {
  return `${BACKEND_URL.replace(/^http/, "ws")}/api/v1${path}`;
}
