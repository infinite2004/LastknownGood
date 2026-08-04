import type { ProjectStatus, RiskLevel } from "@shared/api";
import { ApiError } from "../api/client";

export function StatusBadge({ status }: { status: ProjectStatus }) {
  return <span className={`badge ${status}`}>{status}</span>;
}

export function RiskBadge({ risk }: { risk: RiskLevel }) {
  const label = risk === "low" ? "Low risk" : risk === "caution" ? "Caution" : "Blocked";
  return <span className={`badge risk-${risk}`}>{label}</span>;
}

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="empty">
      <p>{title}</p>
      {hint && <p className="small dim">{hint}</p>}
    </div>
  );
}

/** Turns any thrown error into a user-facing message + optional suggestion. */
export function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    return error.suggestion ? `${error.message} ${error.suggestion}` : error.message;
  }
  if (error instanceof Error) {
    if (error.message.includes("fetch")) {
      return "Can't reach the local backend. Make sure it's running, then try again.";
    }
    return error.message;
  }
  return "Something unexpected happened.";
}

export function formatTime(iso: string): string {
  const date = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`);
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
