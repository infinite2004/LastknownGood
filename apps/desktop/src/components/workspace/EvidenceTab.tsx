import type { DiagnosisProvenance } from "@shared/generated/models";
import { Link } from "react-router-dom";
import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEvidence, useProjectJobs, useToggleEvidenceAi, useUploadEvidence } from "../../api/hooks";
import { del, fetchObjectUrl, get } from "../../api/client";
import type { Evidence } from "@shared/api";
import { EmptyState } from "../common";
import { describeError, formatTime } from "../format";
import { useUiStore } from "../../stores/ui";

const EVIDENCE_TYPES = [
  { value: "wiring_photo", label: "Wiring photo" },
  { value: "component_photo", label: "Component photo" },
  { value: "serial_log", label: "Serial / build receipt or log" },
  { value: "firmware_diff", label: "Firmware source or diff" },
  { value: "screenshot", label: "Screenshot" },
  { value: "notes", label: "Notes or document" },
] as const;
const READY_STATUSES = new Set(["complete", "truncated", "metadata_only"]);

function EvidenceThumbnail({ item }: { item: Evidence }) {
  const [source, setSource] = useState<string>();
  const [error, setError] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const isImage = item.mime_type?.startsWith("image/") === true && READY_STATUSES.has(item.extraction_status);
  useEffect(() => {
    if (!isImage) return;
    let active = true;
    let objectUrl: string | undefined;
    void fetchObjectUrl(`/evidence/${item.id}/content`).then((url) => {
      objectUrl = url;
      if (active) setSource(url);
      else URL.revokeObjectURL(url);
    }).catch(() => { if (active) setError(true); });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [isImage, item.id, item.checksum]);
  if (!isImage) return null;
  if (error) return <p role="status" className="small">Preview unavailable. The local evidence may have been removed or changed.</p>;
  return source ? <div>
    <img className={expanded ? "evidence-expanded" : "evidence-thumbnail"} src={source} alt={`Local preview of ${item.title}`} />
    <button className="small" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>{expanded ? "Shrink image" : "Inspect larger image"}</button>
  </div> : <p className="small dim">Loading local preview…</p>;
}

function statusLabel(status: string) {
  if (status === "complete") return "Ready";
  if (status === "metadata_only") return "Ready · metadata only";
  if (status === "truncated") return "Ready · excerpt limited";
  if (status === "pending") return "Processing";
  if (status === "cancelled") return "Processing cancelled";
  if (status === "failed") return "Processing failed";
  return "Status unknown";
}

export function EvidenceTab({ projectId, provenance }: { projectId: number; provenance?: DiagnosisProvenance | null }) {
  const recordsQuery = useEvidence(projectId);
  const records = recordsQuery.data;
  const scoped = provenance?.project_id === projectId ? provenance : null;
  const removedIds = new Set(scoped?.citations?.filter((item) => item.availability === "removed").map((item) => item.evidence_id));
  const evidence = records?.filter((item) => item.project_id === projectId && !item.deleted_at && !removedIds.has(item.id));
  const selectedId = useUiStore((s) => s.selectedEvidenceId);
  const selectEvidence = useUiStore((s) => s.selectEvidence);
  const selectedCitation = scoped?.citations?.find((item) => item.evidence_id === selectedId && item.reviewed);
  const selectedTombstone = selectedCitation?.availability === "removed" ? selectedCitation : null;
  const historical = useQuery({
    queryKey: ["projects", projectId, "selected-evidence", selectedId],
    enabled: selectedId !== null && evidence !== undefined && !evidence.some((item) => item.id === selectedId) && !selectedTombstone,
    queryFn: () => get<Evidence>(`/evidence/${selectedId}`),
    retry: false,
  });
  const removedRecord = historical.data?.project_id === projectId && historical.data.id === selectedId && historical.data.deleted_at ? historical.data : null;
  const tombstone = selectedTombstone ?? (removedRecord ? { evidence_id: removedRecord.id, title: removedRecord.title, source: removedRecord.source, checksum: removedRecord.checksum, deleted_at: removedRecord.deleted_at } : null);
  const focused = useRef<number | null>(null);
  useEffect(() => {
    if (selectedId === null) { focused.current = null; return; }
    if (focused.current === selectedId || historical.isFetching) return;
    const card = document.getElementById(`evidence-${selectedId}`);
    if (card) {
      card.focus();
      card.scrollIntoView?.({ block: "nearest" });
      focused.current = selectedId;
    }
  }, [selectedId, records, tombstone?.deleted_at, historical.isError, historical.isFetching]);
  const upload = useUploadEvidence(projectId);
  const { data: jobs } = useProjectJobs(projectId);
  const toggleAi = useToggleEvidenceAi(projectId);
  const queryClient = useQueryClient();
  const limits = useQuery({ queryKey: ["settings", "evidence-limits"], queryFn: () => get<{ max_bytes: number; extensions: string[] }>("/settings/evidence-limits") });
  const pushToast = useUiStore((s) => s.pushToast);
  const fileRef = useRef<HTMLInputElement>(null);
  const lock = useRef(false);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [type, setType] = useState<string>("wiring_photo");
  const [busy, setBusy] = useState<number | "upload" | null>(null);
  const [confirmRemoval, setConfirmRemoval] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [refreshRequired, setRefreshRequired] = useState(false);
  const blocked = busy !== null || refreshRequired || recordsQuery.isError;
  const extension = file ? file.name.slice(file.name.lastIndexOf(".")).toLowerCase() : "";
  const fileError = file && limits.data
    ? file.size > limits.data.max_bytes ? "File exceeds the current upload limit."
      : !limits.data.extensions.includes(extension) ? "Unsupported file extension." : null
    : null;
  const currentJobs = (jobs ?? []).filter((job) => job.project_id === projectId && job.kind === "evidence_extraction");
  const activeExtraction = currentJobs.some((job) => job.status === "queued" || job.status === "running");
  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["projects", projectId] });
    await recordsQuery.refetch({ throwOnError: true });
  };
  const run = async (target: number | "upload", action: () => Promise<void>) => {
    if (lock.current || blocked) return;
    lock.current = true; setBusy(target); setError(""); setStatus(""); setConfirmRemoval(null);
    try { await action(); await refresh(); }
    catch (failure) { setError(describeError(failure)); setRefreshRequired(true); }
    finally { lock.current = false; setBusy(null); }
  };
  const clearFile = () => {
    setFile(null);
    if (fileRef.current) fileRef.current.value = "";
  };
  const doUpload = () => {
    if (!file || fileError || !limits.data || activeExtraction) return;
    const form = new FormData();
    form.append("file", file);
    form.append("type", type);
    form.append("title", title.trim() || file.name);
    form.append("background", "true");
    form.append("include_in_ai_context", "false");
    void run("upload", async () => {
      const added = await upload.mutateAsync(form);
      if (added.project_id !== projectId) throw new Error("Unexpected project in upload response. Refresh before retrying.");
      setStatus(`Evidence #${added.id} uploaded locally. Check its processing status below; it is excluded from diagnosis until you enable it.`);
      setTitle(""); clearFile();
    });
  };

  return <div>
    <p className="small"><Link to="/capture-inbox">Review transferred photos in Capture Inbox</Link> and explicitly attach to this project. <Link to={`/projects/${projectId}/jobs`}>Open Jobs &amp; Recovery</Link> for processing recovery.</p>
    {tombstone ? <article id={`evidence-${tombstone.evidence_id}`} tabIndex={-1} className="callout warning" aria-label={`Removed evidence ${tombstone.evidence_id}`}>
      <strong>Removed evidence #{tombstone.evidence_id}: {tombstone.title}</strong>
      <p className="small">Historical identity retained. File contents are not available and cannot be shared.</p>
      {tombstone.source && <p className="small">Source: {tombstone.source} · removed {formatTime(tombstone.deleted_at ?? "")}</p>}
      {tombstone.checksum && <p className="small mono">SHA-256 {tombstone.checksum}</p>}
    </article> : selectedId !== null && evidence && !evidence.some((item) => item.id === selectedId) &&
      <p id={`evidence-${selectedId}`} tabIndex={-1} role="status">{historical.isFetching ? "Checking historical evidence…" : `Referenced evidence #${selectedId} is no longer available in this project.`}</p>}
    <p className="small dim">{limits.data ? `Supported formats: ${limits.data.extensions.join(", ")} · Up to ${(limits.data.max_bytes / 1024 / 1024).toFixed(2)} MiB per file. Contents are validated locally after upload.` : limits.isError ? "Upload limits unavailable. Refresh before selecting a file." : "Loading upload limits…"} New files stay local and are excluded from diagnosis until you enable them.</p>
    <div className="serial-toolbar">
      <input ref={fileRef} type="file" aria-label="Evidence file" accept={limits.data?.extensions.join(",")} disabled={blocked || !limits.data} onChange={(e) => { setFile(e.target.files?.[0] ?? null); setError(""); }} />
      <select aria-label="Evidence type" value={type} disabled={blocked} onChange={(e) => setType(e.target.value)}>
        {EVIDENCE_TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
      </select>
      <input aria-label="Evidence title" maxLength={300} placeholder="Title (optional)" disabled={blocked} value={title} onChange={(e) => setTitle(e.target.value)} />
      <button className="primary" onClick={doUpload} disabled={blocked || !file || !!fileError || !limits.data || activeExtraction}>{busy === "upload" ? "Uploading…" : "Add evidence"}</button>
    </div>
    {file && <p className="small">Selected: {file.name} ({file.size.toLocaleString()} bytes) <button disabled={blocked} onClick={clearFile}>Clear selection</button></p>}
    {fileError && <p role="alert" className="callout error">{fileError}</p>}
    {activeExtraction && <p className="small dim">One evidence extraction at a time. Wait for processing to finish or review the queued job in Jobs &amp; Recovery.</p>}
    {status && <p role="status">{status}</p>}
    {(error || recordsQuery.error) && <p className="callout error" role="alert">{error || describeError(recordsQuery.error)}</p>}
    {(refreshRequired || recordsQuery.isError || limits.isError) && <button disabled={busy !== null} onClick={() => {
      if (lock.current) return;
      lock.current = true; setBusy("upload"); setError("");
      void Promise.all([refresh(), limits.refetch({ throwOnError: true })]).then(() => setRefreshRequired(false)).catch((failure) => setError(describeError(failure))).finally(() => { lock.current = false; setBusy(null); });
    }}>Refresh saved evidence before retry</button>}
    {recordsQuery.isPending ? <p role="status">Loading project evidence…</p> : recordsQuery.isError ? null : !evidence?.length ?
      <EmptyState title="No evidence yet." hint="Photos of wiring, logs and schematics give the diagnosis something concrete to reason about." /> :
      <div className="evidence-grid">
        {evidence.map((item) => {
          const job = currentJobs.find((candidate) => candidate.evidence_id === item.id);
          const processing = (!!item.file_path && item.extraction_status === "pending") || job?.status === "queued" || job?.status === "running";
          const ready = !processing && (READY_STATUSES.has(item.extraction_status) || !item.file_path);
          return <article key={item.id} id={`evidence-${item.id}`} tabIndex={-1} aria-label={`Evidence ${item.id}: ${item.title}`} className="evidence-card">
            <EvidenceThumbnail key={`${item.id}:${item.checksum}:${item.extraction_status}`} item={item} />
            <div className="row-between"><strong className="small">{item.title}</strong><span className="kv-inline">{item.type}</span></div>
            <p className="small dim mono">{formatTime(item.created_at)}</p>
            <p className="small dim">Source: {item.source} · evidence #{item.id}</p>
            <p className="small"><strong>{processing ? "Uploaded · Processing" : !item.file_path ? "Recorded metadata only" : statusLabel(item.extraction_status)}</strong></p>
            {job && <p className="small dim">Extraction job #{job.id} · {job.status} · attempt {job.attempts}/{job.max_attempts}</p>}
            {job?.error_message && (job.status === "failed" || job.status === "cancelled") && <p className="small callout error">{job.error_message} <Link to={`/projects/${projectId}/jobs`}>Review recovery</Link></p>}
            <details><summary>Evidence details</summary>
              {item.source === "capture_import" && <p className="small dim">Capture origin: {typeof item.extraction_metadata.capture_origin_claim === "string" ? item.extraction_metadata.capture_origin_claim.replaceAll("_", " ") : "unknown"} · unverified import claim</p>}
              {item.source === "wearable_import" && <p className="small dim">Historical capture import · origin unverified</p>}
              <p className="small dim">{item.mime_type ?? "No file"}{item.extraction_metadata.truncated === true ? " · truncated to safe limits" : ""}</p>
              {item.checksum && <p className="small mono">SHA-256 {item.checksum}</p>}
              {item.extracted_text && ready && <details><summary>Read local extracted text (may contain private content)</summary><pre className="evidence-text">{item.extracted_text}</pre></details>}
            </details>
            <label className="check small">
              <input type="checkbox" checked={item.include_in_ai_context} disabled={blocked || !ready} onChange={(e) => {
                const include = e.target.checked;
                void run(item.id, async () => {
                  await toggleAi.mutateAsync({ id: item.id, include });
                  pushToast("info", include ? "Available for future diagnosis review. No data transmitted." : "Evidence excluded from future diagnosis review.");
                });
              }} />
              Available for diagnosis
            </label>
            <p className="small dim">{ready ? "Eligibility only; each cloud request still needs approval." : "Unavailable while processing or after a failed extraction."}</p>
            {busy === item.id && <p role="status" className="small">Saving evidence change…</p>}
            <button className="danger small" disabled={blocked || processing} onClick={() => setConfirmRemoval(item.id)}>Remove local evidence…</button>
            {confirmRemoval === item.id && <div className="callout warning">
              <p className="small">Remove evidence #{item.id} from this project? Its local project file and extracted text are removed. Historical identity and checksum remain; existing backups, reviewed snapshots, and Capture Inbox copies may still contain data. The original source file is not removed.</p>
              <button onClick={() => setConfirmRemoval(null)}>Keep evidence</button>{" "}
              <button className="danger" onClick={() => void run(item.id, async () => {
                await del(`/evidence/${item.id}`);
                focused.current = null;
                if (useUiStore.getState().projectScope === projectId) selectEvidence(item.id);
                setStatus(`Evidence #${item.id} removed; historical identity retained.`);
              })}>Confirm removal</button>
            </div>}
          </article>;
        })}
      </div>}
  </div>;
}
