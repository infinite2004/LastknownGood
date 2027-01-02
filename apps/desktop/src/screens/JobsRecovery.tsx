import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import type { Job } from "@shared/api";
import { useCancelJob, useProjectJobs, useRetryJob } from "../api/hooks";
import { EmptyState } from "../components/common";
import { snapshotPath } from "../components/snapshotRoutes";
import { describeError, formatTime } from "../components/format";

type JobStatus = Job["status"];
type StatusFilter = "all" | JobStatus;
type PendingAction = { jobId: number; kind: "cancel" | "retry" };

const STATUS_FILTERS: StatusFilter[] = ["all", "queued", "running", "completed", "failed", "cancelled"];
const STATUS_LABELS: Record<JobStatus, string> = {
  queued: "Queued",
  running: "Running",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
};
const KIND_LABELS: Record<string, string> = {
  diagnosis: "Diagnosis",
  evidence_extraction: "Evidence extraction",
  checkpoint_archive: "Checkpoint archive",
  report_export: "Report export",
  integrity_check: "Integrity check",
};
const LOCAL_RETRY_KINDS = new Set(["evidence_extraction", "checkpoint_archive", "report_export", "integrity_check"]);
const MAX_VISIBLE_JOBS = 50;

function kindLabel(kind: string): string {
  const known = KIND_LABELS[kind];
  if (known) return known;
  const cleaned = kind.replaceAll("_", " ").trim();
  return cleaned ? `${cleaned.charAt(0).toUpperCase()}${cleaned.slice(1)}` : "Unknown job";
}

function statusLabel(status: JobStatus): string {
  return STATUS_LABELS[status] ?? status;
}

function sanitizeErrorText(value: string): string {
  let withoutControls = "";
  for (const char of value) {
    const code = char.charCodeAt(0);
    withoutControls += code < 32 || code === 127 ? " " : char;
  }
  const cleaned = withoutControls.replace(/\s+/g, " ").trim();
  return cleaned.length > 280 ? `${cleaned.slice(0, 277)}…` : cleaned;
}

function sanitizeErrorCode(value: string): string {
  const cleaned = value.replace(/[^A-Za-z0-9_.-]/g, "").slice(0, 64);
  return cleaned || "job_error";
}

function isPublicId(value: unknown): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && value > 0;
}

function publicReferenceLabels(result: Record<string, unknown> | null): string[] {
  if (!result) return [];
  const labels: string[] = [];
  const addReference = (key: string, label: string) => {
    const value = result[key];
    if (isPublicId(value)) labels.push(`${label} #${value}`);
  };
  addReference("diagnosis_id", "Diagnosis");
  addReference("proposed_experiment_id", "Proposed experiment");
  addReference("conversation_id", "Conversation");
  addReference("context_version_id", "Context version");
  addReference("evidence_id", "Evidence");
  addReference("checkpoint_id", "Checkpoint");
  const reportIds = result["report_ids"];
  if (Array.isArray(reportIds)) {
    for (const reportId of reportIds) {
      if (isPublicId(reportId)) labels.push(`Report #${reportId}`);
    }
  }
  return labels;
}

interface JobCardProps {
  job: Job;
  projectId: number;
  busy: boolean;
  pendingKind: "cancel" | "retry" | null;
  confirmingCancel: boolean;
  actionError: string | null;
  hasActiveSameKind: boolean;
  onRequestCancel: () => void;
  onDismissCancel: () => void;
  onConfirmCancel: () => void;
  onRetry: () => void;
}

function JobCard({
  job,
  projectId,
  busy,
  pendingKind,
  confirmingCancel,
  actionError,
  hasActiveSameKind,
  onRequestCancel,
  onDismissCancel,
  onConfirmCancel,
  onRetry,
}: JobCardProps) {
  const title = kindLabel(job.kind);
  const progress = Math.max(0, Math.min(100, Math.round(job.progress)));
  const references = publicReferenceLabels(job.result);
  if (job.kind === "evidence_extraction" && isPublicId(job.evidence_id) && !references.includes(`Evidence #${job.evidence_id}`)) references.push(`Evidence #${job.evidence_id}`);
  const isTerminal = job.status === "failed" || job.status === "cancelled";
  const isRunningLocal = job.status === "running" && job.kind !== "diagnosis";
  const canCancel =
    !job.cancel_requested &&
    (job.status === "queued" || (job.status === "running" && job.kind === "diagnosis"));
  const isLocalRetryKind = LOCAL_RETRY_KINDS.has(job.kind);
  const attemptsRemain = job.attempts < job.max_attempts;
  const canRetry = isTerminal && isLocalRetryKind && attemptsRemain && !hasActiveSameKind;
  const isTerminalDiagnosis = job.kind === "diagnosis" && isTerminal;
  const showFooter =
    canCancel || isTerminalDiagnosis || (isTerminal && isLocalRetryKind) || Boolean(actionError);

  return (
    <article className="job-card" aria-label={`${title} job ${job.id}`}>
      <header className="job-card-head">
        <div className="job-card-title">
          <span className="job-id mono">#{job.id}</span>
          <h2>{title}</h2>
        </div>
        <div className="row">
          {job.cancel_requested && job.status !== "cancelled" && (
            <span className="badge job-cancel-requested">Cancellation requested</span>
          )}
          <span className={`badge job-status-${job.status}`}>{statusLabel(job.status)}</span>
        </div>
      </header>

      <div className="job-progress">
        <div className="job-progress-label">
          <span>Progress</span>
          <span className="mono">{progress}%</span>
        </div>
        <div
          className="job-progress-track"
          role="progressbar"
          aria-label={`Job ${job.id} progress`}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={progress}
        >
          <div className="job-progress-fill" style={{ width: `${progress}%` }} />
        </div>
      </div>

      <dl className="readout job-readout">
        <dt>Attempts</dt>
        <dd>
          {job.attempts} of {job.max_attempts}
        </dd>
        <dt>Created</dt>
        <dd>{formatTime(job.created_at)}</dd>
        <dt>Started</dt>
        <dd>{job.started_at ? formatTime(job.started_at) : "Not started"}</dd>
        <dt>Completed</dt>
        <dd>{job.completed_at ? formatTime(job.completed_at) : "Not finished"}</dd>
        <dt>Updated</dt>
        <dd>{formatTime(job.updated_at)}</dd>
      </dl>

      {(job.error_code || job.error_message) && (
        <p className="callout error job-error">
          <strong>Error{job.error_code ? ` ${sanitizeErrorCode(job.error_code)}` : ""}</strong>
          {job.error_message ? `: ${sanitizeErrorText(job.error_message)}` : ""}
        </p>
      )}

      {references.length > 0 && (
        <p className="small job-refs">
          Public references: <span className="mono">{references.join(" · ")}</span>
        </p>
      )}

      {job.status === "completed" && job.kind === "diagnosis" && job.project_id === projectId && job.result &&
        isPublicId(job.result.conversation_id) && isPublicId(job.result.context_version_id) && (
          <p className="small"><Link to={snapshotPath(projectId, job.result.conversation_id, job.result.context_version_id)}>Open exact saved context</Link> · frozen conversation #{job.result.conversation_id}, context version #{job.result.context_version_id}.</p>
        )}
      {job.cancel_requested && job.status !== "cancelled" && (
        <p className="small dim job-note">
          Cancellation requested. The status remains {statusLabel(job.status).toLowerCase()} until the backend confirms the
          job has stopped.
        </p>
      )}

      {isRunningLocal && (
        <p className="small dim job-note">Running file operations cannot be cancelled mid-write.</p>
      )}

      {showFooter && (
        <footer className="job-actions">
          {canCancel && !confirmingCancel && (
            <button type="button" className="danger" disabled={busy} onClick={onRequestCancel}>
              {pendingKind === "cancel" ? "Cancelling…" : "Cancel job"}
            </button>
          )}
          {isTerminalDiagnosis && (
            <span className="small dim">
              Diagnosis cannot be retried here.{" "}
              <Link to={`/projects/${projectId}`}>Review a fresh exact-context diagnosis in the workspace</Link>.
            </span>
          )}
          {isTerminal && isLocalRetryKind && !attemptsRemain && (
            <span className="small dim">
              Retry attempts exhausted ({job.attempts} of {job.max_attempts} used).
            </span>
          )}
          {isTerminal && isLocalRetryKind && attemptsRemain && hasActiveSameKind && (
            <span className="small dim">
              Retry unavailable while another {title.toLowerCase()} job is queued or running.
            </span>
          )}
          {canRetry && (
            <button type="button" disabled={busy} onClick={onRetry}>
              {pendingKind === "retry" ? "Retrying…" : "Retry job"}
            </button>
          )}
          {confirmingCancel && (
            <div className="callout warning job-confirm" role="group" aria-label={`Confirm cancel job ${job.id}`}>
              <p>
                {job.status === "queued"
                  ? `Cancel this queued ${title.toLowerCase()} job? It will not start.`
                  : `Cancel this running ${title.toLowerCase()} job? Cancellation is a request; the status stays running until the backend confirms the job stopped.`}
              </p>
              <div className="row">
                <button type="button" className="danger" disabled={busy} onClick={onConfirmCancel}>
                  {pendingKind === "cancel" ? "Cancelling…" : "Confirm cancel"}
                </button>
                <button type="button" disabled={busy} onClick={onDismissCancel}>
                  Keep job
                </button>
              </div>
            </div>
          )}
          {actionError && (
            <p className="field-error" role="alert">
              {actionError}
            </p>
          )}
        </footer>
      )}
    </article>
  );
}

function JobsRecoveryForProject({ projectId }: { projectId: number }) {
  const jobsQuery = useProjectJobs(projectId);
  const cancelJob = useCancelJob();
  const retryJob = useRetryJob();
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [confirmCancelId, setConfirmCancelId] = useState<number | null>(null);
  const [pendingAction, setPendingAction] = useState<PendingAction | null>(null);
  const [actionError, setActionError] = useState<{ jobId: number; message: string } | null>(null);

  const projectJobs = (jobsQuery.data ?? [])
    .filter((job) => job.project_id === projectId)
    .slice(0, MAX_VISIBLE_JOBS);
  const visibleJobs = statusFilter === "all" ? projectJobs : projectJobs.filter((job) => job.status === statusFilter);
  const activeByKind = new Set(
    projectJobs
      .filter((job) => job.status === "queued" || job.status === "running")
      .map((job) => job.kind),
  );

  const runAction = async (jobId: number, kind: "cancel" | "retry") => {
    setActionError(null);
    setPendingAction({ jobId, kind });
    try {
      if (kind === "cancel") {
        await cancelJob.mutateAsync(jobId);
      } else {
        await retryJob.mutateAsync(jobId);
      }
      if (kind === "cancel") {
        setConfirmCancelId((current) => (current === jobId ? null : current));
      }
      await queryClient.invalidateQueries({ queryKey: ["projects", projectId, "jobs"] });
    } catch (failure) {
      setActionError({ jobId, message: sanitizeErrorText(describeError(failure)) });
    } finally {
      setPendingAction(null);
    }
  };

  const loading = jobsQuery.isLoading && !jobsQuery.data;
  const queryError = jobsQuery.error ? sanitizeErrorText(describeError(jobsQuery.error)) : null;

  return (
    <main className="page jobs-recovery">
      <div className="page-head">
        <div>
          <span className="page-eyebrow">Local backend queue</span>
          <h1>Jobs &amp; Recovery</h1>
        </div>
        <Link className="button" to={`/projects/${projectId}`}>
          Back to workspace
        </Link>
      </div>

      <p className="small dim">
        Latest {MAX_VISIBLE_JOBS} job records for this project. Only reported status, progress, attempts, timestamps,
        sanitized errors, and public reference IDs are shown; payloads and raw results stay local. App-wide database checks are in <Link to="/recovery">System recovery</Link>.
      </p>

      {loading && <p role="status">Loading jobs…</p>}

      {queryError && (
        <div className="callout error" role="alert">
          <p>Could not load jobs. {queryError}</p>
          <button type="button" onClick={() => void jobsQuery.refetch()}>
            Try again
          </button>
        </div>
      )}

      {!loading && jobsQuery.data && projectJobs.length === 0 && (
        <EmptyState
          title="No jobs for this project yet."
          hint="Diagnosis, evidence extraction, checkpoint archives and report exports appear here when queued. App-wide database checks are in System recovery."
        />
      )}

      {!loading && jobsQuery.data && projectJobs.length > 0 && (
        <>
          <div className="jobs-toolbar">
            <label className="field" htmlFor="job-status-filter">
              Filter by status
              <select
                id="job-status-filter"
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value as StatusFilter)}
              >
                {STATUS_FILTERS.map((status) => (
                  <option key={status} value={status}>
                    {status === "all" ? "All statuses" : statusLabel(status)}
                  </option>
                ))}
              </select>
            </label>
            <p className="small dim jobs-count" role="status">
              Showing {visibleJobs.length} of {projectJobs.length} {projectJobs.length === 1 ? "job" : "jobs"}.
            </p>
          </div>

          {visibleJobs.length === 0 ? (
            <EmptyState
              title={`No ${statusFilter} jobs.`}
              hint="Choose another status or All statuses to see the rest of this project's jobs."
            />
          ) : (
            <div className="job-list">
              {visibleJobs.map((job) => (
                <JobCard
                  key={job.id}
                  job={job}
                  projectId={projectId}
                  busy={pendingAction !== null}
                  pendingKind={pendingAction?.jobId === job.id ? pendingAction.kind : null}
                  confirmingCancel={confirmCancelId === job.id}
                  actionError={actionError?.jobId === job.id ? actionError.message : null}
                  hasActiveSameKind={activeByKind.has(job.kind)}
                  onRequestCancel={() => {
                    setActionError(null);
                    setConfirmCancelId(job.id);
                  }}
                  onDismissCancel={() => {
                    setActionError(null);
                    setConfirmCancelId(null);
                  }}
                  onConfirmCancel={() => void runAction(job.id, "cancel")}
                  onRetry={() => void runAction(job.id, "retry")}
                />
              ))}
            </div>
          )}
        </>
      )}
    </main>
  );
}

export function JobsRecovery() {
  const params = useParams();
  const projectId = Number(params.projectId);
  if (!Number.isSafeInteger(projectId) || projectId <= 0) {
    return (
      <main className="page">
        <div className="callout error" role="alert">
          <p>Invalid project route.</p>
          <Link to="/">Back to projects</Link>
        </div>
      </main>
    );
  }
  return <JobsRecoveryForProject key={projectId} projectId={projectId} />;
}
