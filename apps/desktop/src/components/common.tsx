import type { ProjectStatus, RiskLevel } from "@shared/api";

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
