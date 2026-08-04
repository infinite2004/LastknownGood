import { useRef, useState } from "react";
import { useEvidence, useToggleEvidenceAi, useUploadEvidence } from "../../api/hooks";
import { EmptyState, describeError, formatTime } from "../common";
import { useUiStore } from "../../stores/ui";

const EVIDENCE_TYPES = [
  { value: "photo", label: "Photo" },
  { value: "log", label: "Log file" },
  { value: "schematic", label: "Schematic" },
  { value: "code", label: "Code snippet" },
  { value: "document", label: "Document" },
] as const;

export function EvidenceTab({ projectId }: { projectId: number }) {
  const { data: evidence } = useEvidence(projectId);
  const upload = useUploadEvidence(projectId);
  const toggleAi = useToggleEvidenceAi(projectId);
  const pushToast = useUiStore((s) => s.pushToast);

  const fileRef = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState("");
  const [type, setType] = useState<string>("photo");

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
        <button className="primary" onClick={doUpload} disabled={upload.isPending}>
          {upload.isPending ? "Uploading…" : "Add evidence"}
        </button>
      </div>

      {!evidence || evidence.length === 0 ? (
        <EmptyState
          title="No evidence yet."
          hint="Photos of wiring, logs, and schematics give the diagnosis something concrete to reason about."
        />
      ) : (
        <div className="evidence-grid">
          {evidence.map((item) => (
            <div key={item.id} className="evidence-card">
              <div className="row-between">
                <strong className="small">{item.title}</strong>
                <span className="kv-inline">{item.type}</span>
              </div>
              <p className="small dim mono">{formatTime(item.created_at)}</p>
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
