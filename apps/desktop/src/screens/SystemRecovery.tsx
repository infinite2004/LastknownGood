import { useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import type { Job } from "@shared/api";
import { get, post } from "../api/client";
import { formatTime } from "../components/format";

const CHECKS_KEY = ["system", "integrity-check-jobs"];
const active = (job: Job) => job.status === "queued" || job.status === "running";
const globalCheck = (job: Job) => job.project_id === null && job.kind === "integrity_check";

export function SystemRecovery() {
  const list = useQuery({
    queryKey: CHECKS_KEY,
    queryFn: () => get<Job[]>("/integrity-check-jobs"),
    refetchInterval: (query) => query.state.data?.some((job) => globalCheck(job) && active(job)) ? 1000 : false,
  });
  const requestCheck = useMutation({ mutationFn: () => post<Job>("/integrity-check-jobs"), retry: false });
  const [busy, setBusy] = useState(false);
  const [mustRefresh, setMustRefresh] = useState(false);
  const inFlight = useRef(false);
  const checks = (list.data ?? []).filter(globalCheck).slice(0, 50);
  const checkActive = checks.some(active);
  const canStart = list.isSuccess && !checkActive && !busy && !mustRefresh;

  async function refresh() {
    const updated = await list.refetch();
    if (updated.isSuccess) setMustRefresh(false);
  }
  async function runCheck() {
    if (!canStart || inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    try {
      const submitted = await requestCheck.mutateAsync();
      if (!globalCheck(submitted)) throw new Error("Unexpected job scope");
      const updated = await list.refetch();
      if (!updated.isSuccess || !updated.data?.some((job) => globalCheck(job) && job.id === submitted.id)) setMustRefresh(true);
    } catch {
      // A timeout or lost response does not prove that the check was not queued.
      // Require an explicit read before allowing another request.
      setMustRefresh(true);
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  return <main className="page jobs-recovery">
    <div className="page-head"><div><span className="page-eyebrow">LOCAL DATA / SYSTEM SCOPE</span><h1>System recovery</h1></div><Link className="button" to="/settings">Backup &amp; settings</Link></div>
    <p className="callout info">Check the local SQLite database for consistency. This does not repair or replace data, verify all project artifacts, or send anything to an AI provider.</p>
    <div className="row jobs-toolbar">
      <button className="primary" disabled={!canStart} onClick={() => void runCheck()}>{busy ? "Requesting check…" : "Run database integrity check"}</button>
      <button disabled={busy || list.isFetching} onClick={() => void refresh()}>Refresh history</button>
      {checkActive && <span role="status">A database check is already active.</span>}
    </div>
    {mustRefresh && <p className="callout warning" role="alert">The request outcome is uncertain. Refresh history before starting another check. No automatic retry was attempted.</p>}
    {list.isLoading && <p role="status">Loading system checks…</p>}
    {list.isError && <p className="callout error" role="alert">System check history is unavailable. Refresh before starting another check.</p>}
    {list.isSuccess && <><p className="small dim">Latest 50 app-wide database checks only. Project jobs remain in each project's Jobs &amp; Recovery.</p>
      {checks.length === 0 ? <p className="dim">No system integrity checks recorded yet.</p> : <div className="job-list">
        {checks.map((job) => <article className="job-card" key={job.id} aria-label={`Database check ${job.id}`}>
          <header className="job-card-head"><div className="job-card-title"><span className="mono job-id">#{job.id}</span><h2>Database integrity check</h2></div><span className={`badge job-status-${job.status}`}>{job.status}</span></header>
          <dl className="readout job-readout"><dt>Attempts</dt><dd>{job.attempts} of {job.max_attempts}</dd><dt>Created</dt><dd>{formatTime(job.created_at)}</dd><dt>Finished</dt><dd>{job.completed_at ? formatTime(job.completed_at) : "Not finished"}</dd></dl>
          {job.status === "completed" && <p className="small">{job.result?.integrity === "ok" ? "Database integrity passed." : "Check completed, but a successful integrity outcome was not recorded."}</p>}
          {job.status === "failed" && <p className="callout warning">{job.error_code === "integrity_check_interrupted" ? "Interrupted. A new check is required; this check was not replayed." : "The database check did not complete successfully. Review local diagnostics in Settings, then run a new check if appropriate."}</p>}
          {job.status === "cancelled" && <p className="small dim">This check was cancelled. It does not establish database integrity.</p>}
        </article>)}
      </div>}</>}
    <p className="small dim"><Link to="/settings">Export diagnostics</Link> or make a full backup from Settings. Only explicit actions create a new check.</p>
  </main>;
}
