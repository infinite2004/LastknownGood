import type { DiagnosisProvenance } from "@shared/generated/models";
import { Link } from "react-router-dom";
import { useEffect, useRef, useState } from "react";
import { useCancelJob, useEvidence, useProjectJobs, useRetryJob, useToggleEvidenceAi, useUploadEvidence } from "../../api/hooks";
import { fetchObjectUrl } from "../../api/client";
import type { Evidence } from "@shared/api";
import { EmptyState } from "../common";
import { describeError, formatTime } from "../format";
import { useUiStore } from "../../stores/ui";

const EVIDENCE_TYPES = [
  { value: "wiring_photo", label: "Wiring photo" },
  { value: "component_photo", label: "Component photo" },
  { value: "serial_log", label: "Serial or compiler log" },
  { value: "firmware_diff", label: "Firmware diff" },
  { value: "screenshot", label: "Screenshot" },
  { value: "notes", label: "Notes or document" },
] as const;

function EvidenceThumbnail({ item }: { item: Evidence }) {
  const [source, setSource] = useState<string>();
  const [error, setError] = useState(false);
  const isImage = item.mime_type?.startsWith("image/") === true;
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
  }, [isImage, item.id]);
  if (error) return <p role="status" className="small">Preview unavailable. The local evidence may have been removed or changed.</p>;
  return source ? <img className="evidence-thumbnail" src={source} alt={`Local preview of ${item.title}`} /> : null;
}

export function EvidenceTab({ projectId, provenance }: { projectId: number; provenance?: DiagnosisProvenance | null }) {
  const { data: records } = useEvidence(projectId);
  const scoped = provenance?.project_id === projectId ? provenance : null;
  const removedIds = new Set(scoped?.citations?.filter((item) => item.availability === "removed").map((item) => item.evidence_id));
  const evidence = records?.filter((item) => item.project_id === projectId && !item.deleted_at && !removedIds.has(item.id));
  const selectedId = useUiStore((s) => s.selectedEvidenceId);
  const selectedCitation = scoped?.citations?.find((item) => item.evidence_id === selectedId && item.reviewed);
  const selectedTombstone = selectedCitation?.availability === "removed" ? selectedCitation : null;
  useEffect(() => {
    if (selectedId === null) return;
    const card = document.getElementById(`evidence-${selectedId}`);
    card?.focus();
    card?.scrollIntoView?.({ block: "nearest" });
  }, [selectedId, records, selectedTombstone?.deleted_at]);
  const upload = useUploadEvidence(projectId);
  const { data: jobs } = useProjectJobs(projectId);
  const cancelJob = useCancelJob();
  const retryJob = useRetryJob();
  const toggleAi = useToggleEvidenceAi(projectId);
  const pushToast = useUiStore((s) => s.pushToast);

  const fileRef = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState("");
  const [type, setType] = useState<string>("wiring_photo");

  const doUpload = async () => {
    const file = fileRef.current?.files?.[0];
    if (!file) {
      pushToast("warning", "Choose a file to upload.");
      return;
    }
    const form = new FormData();
    form.append("file", file);
    form.append("type", type);
    form.append("title", title.trim() || file.name);
    form.append("background", "true");
    try {
      await upload.mutateAsync(form);
      pushToast("success", `Evidence "${title.trim() || file.name}" added.`);
      setTitle("");
      if (fileRef.current) fileRef.current.value = "";
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  return (
    <div>
      <p className="small"><Link to="/capture-inbox">Review transferred photos in Capture Inbox</Link> and attach them to this project.</p>
      {selectedTombstone ? (
        <article id={`evidence-${selectedTombstone.evidence_id}`} tabIndex={-1} className="callout warning" aria-label={`Removed evidence ${selectedTombstone.evidence_id}`}>
          <strong>Removed evidence #{selectedTombstone.evidence_id}: {selectedTombstone.title}</strong>
          <p className="small">Historical identity retained. File contents are not available and cannot be shared.</p>
          {selectedTombstone.source && <p className="small">Source: {selectedTombstone.source} · removed {formatTime(selectedTombstone.deleted_at ?? "")}</p>}
          {selectedTombstone.checksum && <p className="small mono">SHA-256 {selectedTombstone.checksum}</p>}
        </article>
      ) : selectedId !== null && evidence && !evidence.some((item) => item.id === selectedId) &&
        <p id={`evidence-${selectedId}`} tabIndex={-1} role="status">Referenced evidence #{selectedId} is no longer available in this project.</p>}
      <div className="serial-toolbar">
        <input ref={fileRef} type="file" aria-label="Evidence file" />
        <select aria-label="Evidence type" value={type} onChange={(e) => setType(e.target.value)}>
          {EVIDENCE_TYPES.map((t) => (
            <option key={t.value} value={t.value}>
              {t.label}
            </option>
          ))}
        </select>
        <input
          aria-label="Evidence title"
          placeholder="Title (optional)"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
        <button className="primary" onClick={() => void doUpload()} disabled={upload.isPending}>
          {upload.isPending ? "Uploading…" : "Add evidence"}
        </button>
      </div>

      {jobs?.some((job) => job.status !== "completed") && (
        <div className="section-gap">
          {jobs.filter((job) => job.status !== "completed").slice(0, 5).map((job) => (
            <div key={job.id} className={`callout ${job.status === "failed" ? "error" : "info"}`} role="status">
              <strong>{job.kind.replaceAll("_", " ")}: {job.status}</strong>
              <span className="small"> · {job.progress}% · attempt {job.attempts}/{job.max_attempts}</span>
              {job.error_message && <p className="small">{job.error_message}</p>}
              {(job.status === "queued" || job.status === "running") && (
                <button onClick={() => cancelJob.mutate(job.id)} disabled={cancelJob.isPending}>Cancel</button>
              )}
              {(job.status === "failed" || job.status === "cancelled") && job.attempts < job.max_attempts && (
                <button onClick={() => retryJob.mutate(job.id)} disabled={retryJob.isPending}>Retry</button>
              )}
            </div>
          ))}
        </div>
      )}

      {!evidence || evidence.length === 0 ? (
        <EmptyState
          title="No evidence yet."
          hint="Photos of wiring, logs, and schematics give the diagnosis something concrete to reason about."
        />
      ) : (
        <div className="evidence-grid">
          {evidence.map((item) => (
            <div key={item.id} id={`evidence-${item.id}`} tabIndex={-1} aria-label={`Evidence ${item.id}: ${item.title}`} className="evidence-card">
              <EvidenceThumbnail item={item} />
              <div className="row-between">
                <strong className="small">{item.title}</strong>
                <span className="kv-inline">{item.type}</span>
              </div>
              <p className="small dim mono">{formatTime(item.created_at)}</p>
              <p className="small dim">Source: {item.source} · evidence #{item.id}</p>
              {item.checksum && <p className="small dim mono">SHA-256 {item.checksum.slice(0, 12)}…</p>}
              <p className="small dim">
                {item.mime_type ?? "No file"} · {item.extraction_status.replaceAll("_", " ")}
                {item.extraction_metadata.truncated === true ? " · truncated to safe limits" : ""}
              </p>
              <label className="check small" title="When off, this file is excluded from the AI diagnosis context.">
                <input
                  type="checkbox"
                  checked={item.include_in_ai_context}
                  onChange={(e) => toggleAi.mutate({ id: item.id, include: e.target.checked })}
                />
                Share with diagnosis
              </label>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
