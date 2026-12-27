import { useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import type { Checkpoint, Report } from "@shared/api";
import { downloadFile, get, post } from "../api/client";
import { useCheckpoints, useCompareCheckpoints, useExportReport, useProjectJobs } from "../api/hooks";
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

interface RestorePreview {
  checkpoint_id: number; destination: string; archive_file_sha256: string;
  archive_integrity: string; physical_functionality: string; restoration_completeness: string;
  writes_performed: boolean; files: Array<{relative_path: string}>; exclusions: unknown[];
}

function RestoreControls({ checkpoint }: { checkpoint: Checkpoint }) {
  const [destination, setDestination] = useState("");
  const [preview, setPreview] = useState<{ input: string; receipt: RestorePreview } | null>(null);
  const [error, setError] = useState(""); const [message, setMessage] = useState("");
  const [pending, setPending] = useState(false);
  const lock = useRef(false);
  const revision = useRef(0);
  const inspect = async () => {
    if (lock.current || !destination.trim()) return;
    lock.current = true;
    const input = destination, version = ++revision.current;
    setError(""); setMessage(""); setPending(true); setPreview(null);
    try {
      const receipt = await post<RestorePreview>(`/checkpoints/${checkpoint.id}/restore-preview`, { destination: input });
      if (revision.current !== version) return;
      if (receipt.checkpoint_id !== checkpoint.id || receipt.archive_file_sha256 !== checkpoint.archive_file_sha256 || receipt.writes_performed !== false || receipt.archive_integrity !== "passed" || !receipt.destination || !Array.isArray(receipt.files)) {
        throw new Error("Restore preview did not match this checkpoint. No extraction was requested.");
      }
      setPreview({ input, receipt });
    } catch (failure) { if (revision.current === version) setError(describeError(failure)); } finally { lock.current = false; setPending(false); }
  };
  const extract = async () => {
    if (lock.current || !preview || preview.input !== destination) return;
    lock.current = true;
    const reviewed = preview.receipt;
    setError(""); setPreview(null); setPending(true);
    try {
      const result = await post<{checkpoint_id: number; destination: string; verification: string; files_extracted: number}>(`/checkpoints/${checkpoint.id}/restore-extract`, { destination: reviewed.destination, approved: true, archive_file_sha256: reviewed.archive_file_sha256 });
      if (result.checkpoint_id !== checkpoint.id || result.destination !== reviewed.destination || result.verification !== "passed" || result.files_extracted !== reviewed.files.length) throw new Error("Extraction receipt could not be matched. Inspect the destination before retrying.");
      setMessage(`Verified ${result.files_extracted} file(s) extracted to ${result.destination}. Select or relink this folder manually. No board or active firmware was changed.`);
    } catch (failure) { setError(`${describeError(failure)} Inspect the destination and generate a new preview before attempting extraction again.`); } finally { lock.current = false; setPending(false); }
  };
  return <details><summary>Preview and extract checkpoint</summary>
    <label className="field">New or empty destination folder<input disabled={pending} value={destination} onChange={(event) => { revision.current++; setDestination(event.target.value); setPreview(null); setMessage(""); setError(""); }} /></label>
    <button disabled={!destination.trim() || pending || !checkpoint.archive_file_sha256} onClick={() => void inspect()}>Preview without writing files</button>
    {preview && <div className="callout info"><p>Archive integrity passed · Restoration completeness: {preview.receipt.restoration_completeness} · {preview.receipt.files.length} files. Physical functionality is unverified. Preview did not create files.</p><p><strong>Reviewed destination:</strong> <span className="mono" style={{ overflowWrap: "anywhere" }}>{preview.receipt.destination}</span></p><p className="mono" style={{ overflowWrap: "anywhere" }}>ZIP SHA-256: {preview.receipt.archive_file_sha256}</p><details><summary>Included files and exclusions</summary><ul>{preview.receipt.files.map((file, i) => <li key={i}>{file.relative_path}</li>)}</ul><p>{preview.receipt.exclusions?.length ?? 0} excluded entries. This is not a complete hardware restore.</p></details><button disabled={pending} onClick={() => void extract()}>Approve extraction into this folder</button><button disabled={pending} onClick={() => setPreview(null)}>Discard preview</button></div>}
    {error && <p role="alert">{error}</p>}{message && <p role="status">{message}</p>}
  </details>;
}

function ReportDownload({ id, projectId }: { id: number; projectId: number }) {
  const result = useQuery({ queryKey: ["projects",projectId,"report",id], queryFn: () => get<Report>(`/reports/${id}?expected_project_id=${projectId}`), retry: false });
  const [pending,setPending]=useState(false);
  const [message,setMessage]=useState("");
  const receipt=result.data;
  const verified=receipt && receipt.id===id && receipt.project_id===projectId && ["markdown","json"].includes(receipt.format) && receipt.checksum && /^[a-f0-9]{64}$/.test(receipt.checksum);
  const download=async () => {
    if (!verified || !receipt || pending) return;
    setPending(true);setMessage("");
    try {
      await downloadFile(`/reports/${id}/download?expected_project_id=${projectId}&expected_sha256=${receipt.checksum}`, `report-${id}.${receipt.format === "markdown" ? "md" : "json"}`);
      setMessage("Verified report handed to the download system.");
    } catch (error) { setMessage(describeError(error)); } finally { setPending(false); }
  };
  if(result.isPending) return <span className="small">Checking report #{id}…</span>;
  if(!verified) return <p className="small" role="alert">Report #{id} unavailable or unverified. <button onClick={() => void result.refetch()}>Refresh report metadata</button></p>;
  return <div className="small checkpoint-report-file"><button disabled={pending} onClick={() => void download()}>Download {receipt.format} report #{id}</button><span className="mono" style={{overflowWrap:"anywhere"}}> SHA-256: {receipt.checksum}</span>{message && <p role="status">{message}</p>}</div>;
}

export function Checkpoints() {
  const projectId = Number(useParams().projectId);
  return <ProjectCheckpoints key={projectId} projectId={projectId} />;
}

function ProjectCheckpoints({ projectId }: { projectId: number }) {
  const checkpointsQuery = useCheckpoints(projectId);
  const checkpoints = checkpointsQuery.data;
  const compare = useCompareCheckpoints();
  const exportReport = useExportReport(projectId);
  const jobs = useProjectJobs(projectId);
  const reportJobs = (jobs.data ?? []).filter(job => job.project_id === projectId && job.kind === "report_export").sort((a,b) => b.id-a.id);
  const activeReport = reportJobs.some(job => job.status === "queued" || job.status === "running");
  const [reportUncertain, setReportUncertain] = useState(false);
  const [expectedJobId, setExpectedJobId] = useState<number | null>(null);
  const busyReport = useRef(false);
  const pushToast = useUiStore((s) => s.pushToast);

  const [selected, setSelected] = useState<number[]>([]);

  const toggle = (id: number) => {
    compare.reset();
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id].slice(-2)));
  };

  const runCompare = async () => {
    if (selected.length !== 2 || compare.isPending) return;
    const [a, b] = [...selected].sort((x, y) => x - y);
    try { await compare.mutateAsync({ left_checkpoint_id: a, right_checkpoint_id: b }); }
    catch (error) { pushToast("error", `Project #${projectId}: ${describeError(error)}`); }
  };

  const doExport = async () => {
    if (busyReport.current || reportUncertain || activeReport || !jobs.isSuccess) return;
    busyReport.current = true;
    try {
      const job = await exportReport.mutateAsync("both");
      if (job.project_id !== projectId || job.kind !== "report_export") throw new Error("Report job did not match this project.");
      setExpectedJobId(job.id);
      const refreshed = await jobs.refetch();
      if (!refreshed.isSuccess || !refreshed.data?.some(saved => saved.id === job.id && saved.project_id === projectId && saved.kind === "report_export")) setReportUncertain(true);
      else setExpectedJobId(null);
      pushToast("info", `Project #${projectId}: report export queued locally.`);
    } catch (error) { setReportUncertain(true); pushToast("error", `Project #${projectId}: ${describeError(error)}`); }
    finally { busyReport.current = false; }
  };

  const download = async (path: string, filename: string) => {
    try { await downloadFile(path, filename); pushToast("success", `Project #${projectId}: verified artifact handed to the download system.`); }
    catch (error) { pushToast("error", describeError(error)); }
  };
  const comparison = compare.data;
  const [first, second] = [...selected].sort((x,y) => x-y);
  const differences = selected.length === 2 && comparison?.left.project_id === projectId && comparison?.right.project_id === projectId && comparison.left.id === first && comparison.right.id === second ? comparison.differences as Differences : undefined;

  return (
    <main className="page">
      <div className="page-head">
        <h1>Checkpoints</h1>
        <div className="row">
          <button onClick={() => void doExport()} disabled={exportReport.isPending || activeReport || reportUncertain || !jobs.isSuccess || jobs.isFetching}>
            {exportReport.isPending ? "Queueing…" : "Export report"}
          </button>
          <Link to={`/projects/${projectId}`} className="button">
            Back to workspace
          </Link>
        </div>
      </div>

      <p className="small dim">Reports and checkpoint archives contain private project data. Downloading does not send them to a provider.</p>
      {reportUncertain && <div className="callout caution" role="alert">The export request may have been accepted. Check saved report jobs before requesting another.<button disabled={jobs.isFetching} onClick={() => void jobs.refetch().then(result => { if (result.isSuccess && (expectedJobId === null || result.data?.some(job => job.id === expectedJobId && job.project_id === projectId && job.kind === "report_export"))) { setReportUncertain(false); setExpectedJobId(null); } })}>Refresh report jobs</button></div>}
      {jobs.isError && <p role="alert">Report jobs unavailable. <button onClick={() => void jobs.refetch()}>Refresh report jobs</button></p>}
      {reportJobs.slice(0,5).map(job => <div key={job.id} className={`callout ${job.status === "failed" ? "error" : "info"}`}>
        <strong>Report job #{job.id}: {job.status}</strong> <span className="small">{job.progress}% · attempt {job.attempts} of {job.max_attempts}</span>
        {job.error_message && <p className="small">{job.error_message.slice(0,280)}</p>}
        {job.status === "completed" && Array.isArray(job.result?.report_ids) && job.result.report_ids.filter((id): id is number => typeof id === "number" && Number.isSafeInteger(id) && id > 0).map(id => <ReportDownload key={id} id={id} projectId={projectId} />)}
      </div>)}
      <Link to={`/projects/${projectId}/jobs`}>All jobs and recovery controls</Link>
      {checkpointsQuery.isError && <p role="alert">Checkpoints unavailable. <button onClick={() => void checkpointsQuery.refetch()}>Refresh checkpoints</button></p>}
      {checkpointsQuery.isError ? null : !checkpoints || checkpoints.length === 0 ? (
        <EmptyState
          title={checkpointsQuery.isPending ? "Loading checkpoints…" : "No checkpoints yet."}
          hint={checkpointsQuery.isPending ? "Reading recorded local checkpoints." : "When the project works, mark it as working and save a checkpoint. That snapshot becomes your safety net."}
        />
      ) : (
        <>
          <p className="small dim">Select two checkpoints to see exactly what changed between them.</p>
          <div className="card-list checkpoint-list">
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
                    {checkpoint.verification_status === "passed" ? "Archive verified at save" : checkpoint.status}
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
                    <div className="mono">Payload checksum {String(checkpoint.manifest.archive_sha256).slice(0, 16)}… · recorded payload checksum; physical operation unverified</div>
                  </div>
                )}
                <button
                  type="button"
                  disabled={!checkpoint.archive_file_sha256}
                  onClick={() => void download(`/checkpoints/${checkpoint.id}/download?expected_sha256=${checkpoint.archive_file_sha256}`, `checkpoint-${checkpoint.id}.zip`)}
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
            <>
            <p className="small">Comparing {comparison?.left.name} → {comparison?.right.name}</p>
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
            </>
          )}
        </>
      )}
    </main>
  );
}
