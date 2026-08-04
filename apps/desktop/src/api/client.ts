/** Authenticated HTTP client. The Tauri shell injects per-launch connection
 * state into webview memory; neither value is persisted in browser storage. */
import { ApiError, createTransport } from "@shared/generated/client";

export { ApiError };

declare global {
  interface Window {
    __LKG_BACKEND__?: string;
    __LKG_LAUNCH_TOKEN__?: string;
  }
}

export const BACKEND_URL: string =
  (typeof window !== "undefined" && window.__LKG_BACKEND__) || "http://127.0.0.1:8724";

export const API = `${BACKEND_URL}/api/v1`;

export function launchToken(): string {
  if (typeof window !== "undefined" && window.__LKG_LAUNCH_TOKEN__) return window.__LKG_LAUNCH_TOKEN__;
  const environment: unknown = import.meta.env;
  if (typeof environment !== "object" || environment === null) return "";
  const candidate = (environment as Record<string, unknown>).VITE_LKG_LAUNCH_TOKEN;
  return typeof candidate === "string" ? candidate : "";
}

async function parseError(response: Response): Promise<never> {
  let detail = `Request failed (HTTP ${response.status}).`;
  let suggestion: string | undefined;
  const code = response.headers.get("X-LKG-Error-Code") ?? undefined;
  try {
    const body = (await response.json()) as { detail?: string; suggestion?: string };
    if (body.detail) detail = body.detail;
    suggestion = body.suggestion;
  } catch {
    /* non-JSON error body */
  }
  suggestion ??= response.headers.get("X-LKG-Suggestion") ?? undefined;
  throw new ApiError(response.status, detail, suggestion, code);
}

const generatedTransport = createTransport({ baseUrl: API, launchToken });

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  if (!(init?.body instanceof FormData)) {
    const body = typeof init?.body === "string" ? JSON.parse(init.body) as unknown : undefined;
    return generatedTransport.request<T>(init?.method ?? "GET", path, body);
  }
  const headers = new Headers(init?.headers);
  const token = launchToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (!(init?.body instanceof FormData) && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const response = await fetch(`${API}${path}`, {
    ...init,
    headers,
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

export function websocketProtocols(): string[] {
  const token = launchToken();
  return token ? ["lkg-auth", token] : [];
}

export async function downloadFile(path: string, fallbackName: string): Promise<void> {
  const headers = new Headers();
  const token = launchToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`${API}${path}`, { headers });
  if (!response.ok) await parseError(response);
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const encodedName = /filename\*=UTF-8''([^;]+)/i.exec(disposition)?.[1];
  const plainName = /filename="?([^";]+)"?/i.exec(disposition)?.[1];
  const filename = encodedName ? decodeURIComponent(encodedName) : plainName ?? fallbackName;
  const objectUrl = URL.createObjectURL(await response.blob());
  try {
    const anchor = document.createElement("a");
    anchor.href = objectUrl;
    anchor.download = filename;
    anchor.click();
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}

export async function fetchObjectUrl(path: string): Promise<string> {
  const headers = new Headers();
  const token = launchToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`${API}${path}`, { headers });
  if (!response.ok) await parseError(response);
  return URL.createObjectURL(await response.blob());
}
