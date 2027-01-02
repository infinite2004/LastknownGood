import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { CaptureItemOut } from "@shared/generated/models";
import { del, fetchObjectUrl, get, post, postForm, request } from "../api/client";
import { useExperiments, useObservations, useProjects } from "../api/hooks";
import { selectDirectory } from "../api/native";
import { describeError } from "../components/format";

interface InboxStatus { enabled: boolean; watch_path: string | null; watch_error: string | null; max_bytes: number; max_pixels: number; max_items: number }
interface Transfer { origin: string; id: string; file: File; state: "uploading" | "failed"; error?: string }

function ReviewedCapture({ item }: { item: CaptureItemOut }) {
  const projects = useProjects().data ?? [];
  const [projectId, setProjectId] = useState(item.project_id ?? 0);
  const observations = useObservations(projectId).data ?? [];
  const experiments = useExperiments(projectId).data ?? [];
  const [symptom, setSymptom] = useState(""); const [experiment, setExperiment] = useState("");
  const [include, setInclude] = useState(false); const [source, setSource] = useState("");
  const [error, setError] = useState(""); const [pending, setPending] = useState(false);
  const [confirmRemove, setConfirmRemove] = useState(false);
  const queries = useQueryClient();
  useEffect(() => {
    let active = true; let url = "";
    void fetchObjectUrl(`/capture-inbox/items/${item.id}/content`).then((value) => {
      url = value; if (active) setSource(value); else URL.revokeObjectURL(value);
    }).catch((failure: unknown) => { if (active) setError(describeError(failure)); });
    return () => { active = false; if (url) URL.revokeObjectURL(url); };
  }, [item.id]);
  const attach = async () => {
    setPending(true); setError("");
    try {
      await post(`/capture-inbox/items/${item.id}/attach`, { project_id: projectId, observation_id: symptom ? Number(symptom) : null,
        experiment_id: experiment ? Number(experiment) : null, include_in_ai_context: include });
      await queries.invalidateQueries({ queryKey: ["capture-items"] });
      await queries.invalidateQueries({ queryKey: ["projects", projectId] });
    } catch (failure) { setError(describeError(failure)); } finally { setPending(false); }
  };
  const remove = async () => {
    setPending(true); setError("");
    try { await del(`/capture-inbox/items/${item.id}`); await queries.invalidateQueries({ queryKey: ["capture-items"] }); }
    catch (failure) { setError(describeError(failure)); } finally { setPending(false); }
  };
  return <article className="panel capture-card" aria-label={`Review ${item.title}`}>
    <h2>{item.title}</h2>
    {source && <img src={source} alt={`Normalized local photograph: ${item.title}`} style={{ maxWidth: "100%", maxHeight: 320, objectFit: "contain" }} />}
    <p className="small dim">{item.width} × {item.height} · {Math.ceil(item.size_bytes / 1024)} KB · metadata stripped · orientation normalized</p>
    <p className="small">Origin: {(item.provenance ?? "unknown").replaceAll("_", " ")} · unverified import claim. No authenticated glasses connection exists.</p>
    <p className="small mono">SHA-256: {item.normalized_sha256}</p>
    {item.status === "imported" ? <p role="status">Attached to project evidence. <Link to={`/projects/${item.project_id}`}>Open workspace</Link></p> : <>
      <label className="field">Choose project<select value={projectId || ""} onChange={(event) => { setProjectId(Number(event.target.value)); setSymptom(""); setExperiment(""); }}><option value="">Select explicitly…</option>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label>
      {projectId > 0 && <>
        <label className="field">Existing symptom (optional)<select value={symptom} onChange={(event) => setSymptom(event.target.value)}><option value="">No symptom association</option>{observations.filter((o) => o.type === "symptom").map((o) => <option key={o.id} value={o.id}>{o.content.slice(0, 90)}</option>)}</select></label>
        <label className="field">Existing experiment (optional)<select value={experiment} onChange={(event) => setExperiment(event.target.value)}><option value="">No experiment association</option>{experiments.map((e) => <option key={e.id} value={e.id}>{e.title}</option>)}</select></label>
      </>}
      <label><input type="checkbox" checked={include} onChange={(event) => setInclude(event.target.checked)} /> Make available for a future diagnosis context (still requires cloud preview and approval)</label>
      <button disabled={!projectId || pending} onClick={() => void attach()}>Attach reviewed photo as evidence</button>
    </>}
    {error && <p role="alert" className="err">{error}</p>}
    <button className="ghost" disabled={pending} onClick={() => setConfirmRemove(true)}>Remove inbox copy</button>
    {confirmRemove && <div className="callout warning"><p>Remove the inbox copy? Evidence already attached to a project is retained.</p><button disabled={pending} onClick={() => void remove()}>Confirm inbox removal</button><button onClick={() => setConfirmRemove(false)}>Keep photo</button></div>}
  </article>;
}

export function CaptureInbox() {
  const queries = useQueryClient();
  const status = useQuery({ queryKey: ["capture-status"], queryFn: () => get<InboxStatus>("/capture-inbox/status"), refetchInterval: 2000 });
  const items = useQuery({ queryKey: ["capture-items"], queryFn: () => get<CaptureItemOut[]>("/capture-inbox/items"), refetchInterval: 2000 });
  const [transfers, setTransfers] = useState<Transfer[]>([]); const [error, setError] = useState("");
  const [origin, setOrigin] = useState("manual");
  const [watchPath, setWatchPath] = useState(""); const [saving, setSaving] = useState(false);
  const savedWatchPath = status.data?.watch_path;
  useEffect(() => { setWatchPath(savedWatchPath ?? ""); }, [savedWatchPath]);
  const configure = async (enabled: boolean, path: string | null) => {
    setSaving(true); setError("");
    try {
      await request("/capture-inbox/settings", { method: "PUT", body: JSON.stringify({ enabled, watch_path: path }) });
      await queries.invalidateQueries({ queryKey: ["capture-status"] });
    } catch (failure) { setError(describeError(failure)); } finally { setSaving(false); }
  };
  const transfer = async (entry: Transfer) => {
    setTransfers((old) => [...old.filter((row) => row.id !== entry.id), { ...entry, state: "uploading", error: undefined }]);
    const form = new FormData(); form.append("file", entry.file); form.append("source", entry.origin);
    try {
      await postForm<CaptureItemOut>("/capture-inbox/items", form);
      setTransfers((old) => old.filter((row) => row.id !== entry.id));
      await queries.invalidateQueries({ queryKey: ["capture-items"] });
    } catch (failure) { setTransfers((old) => old.map((row) => row.id === entry.id ? { ...row, state: "failed", error: describeError(failure) } : row)); }
  };
  const importFiles = async (files: File[]) => {
    if (!status.data?.enabled) { setError("Enable experimental Capture Inbox before importing."); return; }
    if (files.length + transfers.length > 5) { setError("Import at most five photos at a time. Retry or remove failed transfers first."); return; }
    for (const file of files) await transfer({ id: crypto.randomUUID(), file, state: "uploading", origin });
  };
  const chooseFolder = async () => {
    try { const folder = await selectDirectory("capture"); if (folder) setWatchPath(folder); }
    catch (failure) { setError(describeError(failure)); }
  };
  return <main className="page">
    <h1>Capture Inbox <span className="badge caution">Experimental</span></h1>
    <p>Import JPEG/PNG photos transferred from Ray-Ban Meta glasses through your phone or ordinary photo sharing. No glasses connection or wearable device is required.</p>
    <details className="panel"><summary>Ray-Ban and iPhone transfer guide</summary>
      <p className="small">Connection status: manual transfer only. The desktop does not connect directly to the glasses, request camera access, or stream frames.</p>
      <ol className="small">
        <li>Complete glasses pairing in Meta AI on your iPhone. Bluetooth audio alone does not establish camera access.</li>
        <li>Capture a photograph of your own bench using the glasses and import it to the phone. If using the separate CameraAccess developer sample, register it, start a camera session, review the captured photo, then end the session.</li>
        <li>Share the reviewed image as JPEG or PNG to this Mac (for example, AirDrop). Convert HEIC locally before importing.</li>
        <li>Enable this inbox, choose the actual source claim, and import the file. Inspect the normalized image, explicitly choose a project, and attach it. AI sharing stays off unless you opt in.</li>
      </ol>
      <p className="small dim">If the sample reports Device not connected, check glasses registration and Developer Mode in Meta AI before retrying. Mock-device tests are simulated and must not be submitted as genuine wearable observations.</p>
    </details>
    <p className="callout warning">Photographs do not prove continuity, voltage, current, safe wiring, or the firmware actually running. Review each photo before selecting a project. Offline Demo is simulated and does not inspect image pixels. Nothing is sent to a cloud provider during import.</p>
    {status.error && <p role="alert">{describeError(status.error)}</p>}{items.error && <p role="alert">{describeError(items.error)}</p>}
    {!status.data?.enabled ? <button disabled={saving || !status.data} onClick={() => void configure(true, null)}>Enable experimental Capture Inbox</button> : <>
      <label className="field">Photo source claim<select value={origin} onChange={(event) => setOrigin(event.target.value)}><option value="manual">Manual import</option><option value="phone_transfer">Phone transfer</option><option value="desktop_camera">Desktop camera</option><option value="claimed_wearable">Claimed wearable photo (unverified)</option></select></label>
      <div className="panel" onDragOver={(event) => event.preventDefault()} onDrop={(event) => { event.preventDefault(); void importFiles(Array.from(event.dataTransfer.files)); }}>
        <label className="field">Choose transferred photographs<input type="file" accept="image/jpeg,image/png" multiple onChange={(event) => { void importFiles(Array.from(event.target.files ?? [])); event.target.value = ""; }} /></label>
        <p>Or drop photographs here. JPEG/PNG only; HEIC/HEIF must first be exported as JPEG/PNG. Files are decoded locally with byte/pixel bounds; metadata is removed.</p>
        <p className="small dim">Up to {status.data.max_items} inbox copies. Remove reviewed copies when full; attached evidence is retained.</p>
      </div>
      <details><summary>Optional dedicated transfer folder</summary>
        <p>The watcher reads completed JPEG/PNG transfers from this folder only while enabled. Files must be stable for at least two seconds. Source files are never modified.</p>
        <label className="field">Transfer folder<input value={watchPath} onChange={(event) => setWatchPath(event.target.value)} /></label>
        <button onClick={() => void chooseFolder()}>Choose transfer folder</button>
        <button disabled={saving} onClick={() => void configure(true, watchPath.trim() || null)}>Save watcher settings</button>
        <button onClick={() => { void post("/capture-inbox/retry-watch").catch((failure: unknown) => setError(describeError(failure))); }}>Retry failed watched files</button>
        {status.data.watch_error && <p role="alert">{status.data.watch_error}</p>}
      </details>
      <button className="ghost" disabled={saving} onClick={() => void configure(false, null)}>Disable Capture Inbox and watcher</button>
    </>}
    {error && <p role="alert" className="err">{error}</p>}
    {transfers.map((entry) => <div key={entry.id} className="callout info"><span>{entry.file.name}: {entry.state}</span>{entry.error && <p role="alert">{entry.error}</p>}{entry.state === "failed" && <><button onClick={() => void transfer(entry)}>Retry transfer</button><button onClick={() => setTransfers((old) => old.filter((row) => row.id !== entry.id))}>Remove failed transfer</button></>}</div>)}
    <div className="card-list">{items.data?.map((item) => <ReviewedCapture key={item.id} item={item} />)}</div>
  </main>;
}
