import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import type { Checkpoint } from "@shared/api";
import { downloadFile, post } from "../api/client";
import { useCancelJob, useCheckpoints, useCompareCheckpoints, useExportReport, useJob, useRetryJob } from "../api/hooks";
import { EmptyState } from "../components/common";
import { describeError, formatDiffValue, formatTime } from "../components/format";
import { useUiStore } from "../stores/ui";

/* Diff payload shapes from app.domain.comparison.compare_snapshots */
type Scalar = { from: unknown; to: unknown } | null;
interface KeyedDiff {
  added: string[];
  removed: string[];
  changed: Array<Record<string, unknown> & { changes: Record<string, { from: unknown; to: unknown }> }>;
}
interface MappingDiff { added: string[]; removed: string[]; changed: string[] }
interface Differences {
  identical?: boolean;
  pins?: KeyedDiff;
  components?: KeyedDiff;
  firmware?: MappingDiff;
  dependencies?: MappingDiff;
  evidence?: MappingDiff;
  power?: Scalar;
  board?: Scalar;
  serial?: { port: Scalar; baud_rate: Scalar };
  git?: { commit: Scalar; branch: Scalar; dirty: Scalar };
}

function FromTo({ change }: { change: { from: unknown; to: unknown } }) {
  return (
    <>
      <span className="diff-from">{formatDiffValue(change.from)}</span>
      {" → "}
      <span className="diff-to">{formatDiffValue(change.to)}</span>
    </>
  );
}

function KeyedDiffBlock({ title, diff, keyName }: { title: string; diff?: KeyedDiff; keyName: string }) {
  if (!diff || (diff.added.length === 0 && diff.removed.length === 0 && diff.changed.length === 0)) return null;
  return (
    <div className="diff-block">
      <h4>{title}</h4>
      {diff.added.map((name) => (
        <p key={`a-${name}`} className="diff-change">
          {name}: <span className="diff-to">added</span>
        </p>
      ))}
      {diff.removed.map((name) => (
        <p key={`r-${name}`} className="diff-change">
          {name}: <span className="diff-from">removed</span>
        </p>
      ))}
      {diff.changed.map((item, i) => (
        <div key={`c-${i}`}>
          {Object.entries(item.changes).map(([field, change]) => (
            <p key={field} className="diff-change">
              {formatDiffValue(item[keyName])} {field}: <FromTo change={change} />
            </p>
          ))}
        </div>
      ))}
    </div>
  );
}

function MappingDiffBlock({ title, diff }: { title: string; diff?: MappingDiff }) {
  if (!diff || (diff.added.length === 0 && diff.removed.length === 0 && diff.changed.length === 0)) return null;
  return (
    <div className="diff-block">
      <h4>{title}</h4>
      {diff.added.map((name) => (
        <p key={`a-${name}`} className="diff-change">
          {name}: <span className="diff-to">added</span>
        </p>
      ))}
      {diff.removed.map((name) => (
        <p key={`r-${name}`} className="diff-change">
          {name}: <span className="diff-from">removed</span>
        </p>
      ))}
      {diff.changed.map((name) => (
        <p key={`c-${name}`} className="diff-change">
          {name}: <span className="diff-to">changed</span>
        </p>
      ))}
    </div>
  );
}

function ScalarDiffBlock({ title, entries }: { title: string; entries: Array<[string, Scalar | undefined]> }) {
  const active = entries.filter((entry): entry is [string, { from: unknown; to: unknown }] => Boolean(entry[1]));
  if (active.length === 0) return null;
  return (
    <div className="diff-block">
      <h4>{title}</h4>
      {active.map(([label, change]) => (
        <p key={label} className="diff-change">
          {label}: <FromTo change={change} />
        </p>
      ))}
    </div>
  );
}

function RestoreControls({ checkpoint }: { checkpoint: Checkpoint }) {
  const [destination, setDestination] = useState("");
  const [preview, setPreview] = useState<{ archive_file_sha256: string; restoration_completeness: string; files: unknown[] } | null>(null);
  const [error, setError] = useState(""); const [message, setMessage] = useState(""); const [pending, setPending] = useState(false);
  const inspect = async () => {
    setError(""); setMessage(""); setPending(true); setPreview(null);
    try { setPreview(await post(`/checkpoints/${checkpoint.id}/restore-preview`, { destination })); }
    catch (failure) { setError(describeError(failure)); } finally { setPending(false); }
  };
  const extract = async () => {
    if (!preview) return;
    setError(""); setPending(true);
    try {
      await post(`/checkpoints/${checkpoint.id}/restore-extract`, { destination, approved: true, archive_file_sha256: preview.archive_file_sha256 });
      setMessage("Verified files extracted. Select or relink this folder in project settings when ready. No board or active firmware was changed."); setPreview(null);
    } catch (failure) { setError(describeError(failure)); } finally { setPending(false); }
  };
  return <details><summary>Preview and extract checkpoint</summary>
    <label className="field">New or empty destination folder<input value={destination} onChange={(event) => { setDestination(event.target.value); setPreview(null); setMessage(""); }} /></label>
    <button disabled={!destination.trim() || pending} onClick={() => void inspect()}>Preview without writing files</button>
    {preview && <div className="callout info"><p>Archive integrity passed · Restoration completeness: {preview.restoration_completeness} · {preview.files.length} files. Physical functionality is unverified. Preview did not create files.</p><p className="mono">ZIP SHA-256: {preview.archive_file_sha256}</p><button disabled={pending} onClick={() => void extract()}>Approve extraction into this folder</button></div>}
    {error && <p role="alert">{error}</p>}{message && <p role="status">{message}</p>}
  </details>;
}

export function Checkpoints() {
  const params = useParams();
  const projectId = Number(params.projectId);
  const { data: checkpoints } = useCheckpoints(projectId);
  const compare = useCompareCheckpoints();
  const exportReport = useExportReport(projectId);
  const [reportJobId, setReportJobId] = useState<number | null>(null);
  const reportJob = useJob(reportJobId).data;
  const cancelJob = useCancelJob();
  const retryJob = useRetryJob();
  const pushToast = useUiStore((s) => s.pushToast);

  const [selected, setSelected] = useState<number[]>([]);

  useEffect(() => {
    if (reportJob?.status === "completed") pushToast("success", "Report export complete. Download it below.");
  }, [pushToast, reportJob?.status]);

  const toggle = (id: number) => {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id].slice(-2)));
  };

  const runCompare = async () => {
    if (selected.length !== 2) return;
    const [a, b] = [...selected].sort((x, y) => x - y);
    try {
      await compare.mutateAsync({ left_checkpoint_id: a, right_checkpoint_id: b });
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  const doExport = async () => {
    try {
      const job = await exportReport.mutateAsync("both");
      setReportJobId(job.id);
      pushToast("info", "Report export queued locally.");
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  const download = async (path: string, filename: string) => {
    try {
      await downloadFile(path, filename);
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  const differences = compare.data?.differences as Differences | undefined;

  return (
    <main className="page">
      <div className="page-head">
        <h1>Checkpoints</h1>
        <div className="row">
          <button onClick={() => void doExport()} disabled={exportReport.isPending}>
            {exportReport.isPending ? "Queueing…" : "Export report"}
          </button>
          <Link to={`/projects/${projectId}`} className="button">
            Back to workspace
          </Link>
        </div>
      </div>

      {reportJob && (
        <div className={`callout ${reportJob.status === "failed" ? "error" : "info"}`} role="status">
          <strong>Report job: {reportJob.status}</strong>{" "}
          <span className="small">{reportJob.progress}% · attempt {reportJob.attempts} of {reportJob.max_attempts}</span>
          {reportJob.error_message && <p className="small">{reportJob.error_message}</p>}
          {(reportJob.result?.report_ids as number[] | undefined)?.map((reportId, index) => (
            <button
              type="button"
              key={reportId}
              onClick={() => void download(`/reports/${reportId}/download`, `report-${reportId}.${index === 0 ? "md" : "json"}`)}
              style={{ marginRight: 10 }}
            >
              Download {index === 0 ? "markdown" : "json"}
            </button>
          ))}
          {(reportJob.status === "queued" || reportJob.status === "running") && (
            <button className="danger" onClick={() => cancelJob.mutate(reportJob.id)} disabled={cancelJob.isPending}>Cancel</button>
          )}
          {(reportJob.status === "failed" || reportJob.status === "cancelled") && reportJob.attempts < reportJob.max_attempts && (
            <button onClick={() => retryJob.mutate(reportJob.id)} disabled={retryJob.isPending}>Retry</button>
          )}
        </div>
      )}

      {!checkpoints || checkpoints.length === 0 ? (
        <EmptyState
          title="No checkpoints yet."
          hint="When the project works, mark it as working and save a checkpoint. That snapshot becomes your safety net."
        />
      ) : (
        <>
          <p className="small dim">Select two checkpoints to see exactly what changed between them.</p>
          <div className="card-list">
            {checkpoints.map((checkpoint: Checkpoint) => (
              <div key={checkpoint.id} className="project-card">
                <div className="project-card-head">
                  <label className="check">
                    <input
                      type="checkbox"
                      checked={selected.includes(checkpoint.id)}
                      onChange={() => toggle(checkpoint.id)}
                      aria-label={`Select ${checkpoint.name} for comparison`}
                    />
                    <strong>{checkpoint.name}</strong>
                  </label>
                  <span className={`badge ${checkpoint.verification_status === "passed" ? "working" : "caution"}`}>
                    {checkpoint.verification_status === "passed" ? "verified" : checkpoint.status}
                  </span>
                </div>
                <RestoreControls checkpoint={checkpoint} />
                {checkpoint.description && <p className="small dim">{checkpoint.description}</p>}
                <p className="small mono dim">
                  {formatTime(checkpoint.created_at)}
                  {checkpoint.git_commit ? ` · ${checkpoint.git_commit.slice(0, 8)}` : ""}
                  {checkpoint.firmware_hash ? ` · fw ${checkpoint.firmware_hash.slice(0, 8)}` : ""}
                </p>
                {checkpoint.manifest && (
                  <div className="small">
                    <div>Manifest v{String(checkpoint.manifest.manifest_version)} · completeness {String(checkpoint.manifest.completeness)}</div>
                    <div>Included {(checkpoint.manifest.firmware_files as unknown[] | undefined)?.length ?? 0} · excluded {(checkpoint.manifest.excluded_files as unknown[] | undefined)?.length ?? 0}</div>
                    <div className="mono">Payload checksum {String(checkpoint.manifest.archive_sha256).slice(0, 16)}… · archive integrity passed; physical operation unverified</div>
                  </div>
                )}
                <button
                  type="button"
                  onClick={() => void download(`/checkpoints/${checkpoint.id}/download`, `checkpoint-${checkpoint.id}.zip`)}
                  className="small"
                >
                  Download firmware archive
                </button>
              </div>
            ))}
          </div>

          <div className="row section-gap">
            <button className="primary" onClick={() => void runCompare()} disabled={selected.length !== 2 || compare.isPending}>
              {compare.isPending ? "Comparing…" : "Compare selected"}
            </button>
            {selected.length !== 2 && <span className="small dim">Pick exactly two.</span>}
          </div>

          {differences && (
            <div className="diff-grid section-gap">
              {differences.identical ? (
                <div className="callout info">These two checkpoints are identical — nothing changed between them.</div>
              ) : (
                <>
                  <KeyedDiffBlock title="Pins" diff={differences.pins} keyName="signal_name" />
                  <KeyedDiffBlock title="Components" diff={differences.components} keyName="model" />
                  <MappingDiffBlock title="Firmware files" diff={differences.firmware} />
                  <MappingDiffBlock title="Dependencies" diff={differences.dependencies} />
                  <ScalarDiffBlock
                    title="Setup"
                    entries={[
                      ["power", differences.power],
                      ["board", differences.board],
                      ["serial port", differences.serial?.port],
                      ["baud rate", differences.serial?.baud_rate],
                    ]}
                  />
                  <ScalarDiffBlock
                    title="Git"
                    entries={[
                      ["commit", differences.git?.commit],
                      ["branch", differences.git?.branch],
                      ["dirty", differences.git?.dirty],
                    ]}
                  />
                  <MappingDiffBlock title="Evidence" diff={differences.evidence} />
                </>
              )}
            </div>
          )}
        </>
      )}
    </main>
  );
}
