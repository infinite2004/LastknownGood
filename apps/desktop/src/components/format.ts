/** Pure presentation helpers.
 *
 * These live apart from the component modules so that every `.tsx` file exports
 * components only — a requirement for React Fast Refresh to work during
 * development, and enforced by `react-refresh/only-export-components`.
 */
import { ApiError } from "../api/client";

/** Turns any thrown error into a user-facing message + optional suggestion.
 *
 * Stage 20 requires every error to carry a plain-language explanation and a
 * suggested next step; the backend supplies both via `detail` + `suggestion`.
 */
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

/** Render a diff value from JSON without ever producing "[object Object]".
 *
 * Comparison payloads are `unknown` by construction — the backend diffs
 * arbitrary snapshot fields — so a nested object or array must still be shown
 * legibly. Getting this wrong makes the checkpoint compare screen useless
 * precisely when a user needs it most.
 */
export function formatDiffValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "string") return value.length > 0 ? value : "(empty)";
  if (typeof value === "number" || typeof value === "boolean" || typeof value === "bigint") return String(value);
  try {
    return JSON.stringify(value) ?? "—";
  } catch {
    return "(unrenderable value)";
  }
}
