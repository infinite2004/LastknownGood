import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import type { ProjectState } from "@shared/api";
import {
  useAddObservation,
  useCreateCheckpoint,
  useCancelJob,
  useJob,
  useRetryJob,
  useUpdateProject,
  useUploadEvidence,
} from "../../api/hooks";
import { EmptyState, StatusBadge } from "../common";
import { describeError, formatTime } from "../format";
import { useUiStore } from "../../stores/ui";
import { inspectCircuitPhoto, type CaptureQuality } from "./cameraQuality";

function SymptomForm({ projectId, onDone }: { projectId: number; onDone: () => void }) {
  const [content, setContent] = useState("");
  const [expected, setExpected] = useState("");
  const [recentChange, setRecentChange] = useState("");
  const [photoName, setPhotoName] = useState("");
  const [photoFile, setPhotoFile] = useState<File | null>(null);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraError, setCameraError] = useState("");
  const [photoPreview, setPhotoPreview] = useState("");
  const [photoQuality, setPhotoQuality] = useState<CaptureQuality | null>(null);
  const [qualityError, setQualityError] = useState("");
  const [boardConfirmed, setBoardConfirmed] = useState(false);
  const photoRef = useRef<HTMLInputElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const mountedRef = useRef(true);
  const addObservation = useAddObservation(projectId);
  const uploadEvidence = useUploadEvidence(projectId);
  const pushToast = useUiStore((s) => s.pushToast);

  const stopCamera = () => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    setCameraOpen(false);
  };

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (!photoFile) {
      setPhotoPreview("");
      setPhotoQuality(null);
      setQualityError("");
      return;
    }
    const objectUrl = URL.createObjectURL(photoFile);
    let active = true;
    setPhotoPreview(objectUrl);
    setPhotoQuality(null);
    setQualityError("");
    void inspectCircuitPhoto(photoFile)
      .then((quality) => {
        if (active) setPhotoQuality(quality);
      })
      .catch((error: unknown) => {
        if (active) setQualityError(error instanceof Error ? error.message : "The image could not be checked.");
      });
    return () => {
      active = false;
      URL.revokeObjectURL(objectUrl);
    };
  }, [photoFile]);

  useEffect(() => {
    if (cameraOpen && videoRef.current && streamRef.current) {
      videoRef.current.srcObject = streamRef.current;
      void videoRef.current.play();
    }
  }, [cameraOpen]);

  const startCamera = async () => {
    setCameraError("");
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError("Camera capture is unavailable here. Choose an existing photo instead.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: { ideal: "environment" } },
      });
      if (!mountedRef.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      streamRef.current = stream;
      setCameraOpen(true);
    } catch (error) {
      if (mountedRef.current) {
        setCameraError(error instanceof Error ? error.message : "Camera access was not granted.");
      }
    }
  };

  const capturePhoto = async () => {
    const video = videoRef.current;
    if (!video || video.videoWidth === 0 || video.videoHeight === 0) return;
    const scale = Math.min(1, 2048 / Math.max(video.videoWidth, video.videoHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    canvas.getContext("2d")?.drawImage(video, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.9));
    if (!blob) {
      setCameraError("The camera frame could not be captured. Try again or choose a photo.");
      return;
    }
    const file = new File([blob], `circuit-${new Date().toISOString().replaceAll(":", "-")}.jpg`, { type: "image/jpeg" });
    setPhotoFile(file);
    setPhotoName(file.name);
    setBoardConfirmed(false);
    if (photoRef.current) photoRef.current.value = "";
    stopCamera();
  };

  const submit = async () => {
    if (!content.trim()) return;
    try {
      await addObservation.mutateAsync({ type: "symptom", content: [expected.trim() ? `Expected: ${expected.trim()}` : "", `Observed: ${content.trim()}`, recentChange.trim() ? `Recent change: ${recentChange.trim()}` : ""].filter(Boolean).join("\n") });
      const photo = photoFile;
      if (photo) {
        const form = new FormData();
        form.append("file", photo);
        form.append("type", "wiring_photo");
        form.append("title", `Circuit photo — ${content.trim().slice(0, 80)}`);
        form.append("background", "false");
        try {
          await uploadEvidence.mutateAsync(form);
        } catch (error) {
          pushToast("warning", `Symptom saved, but the circuit photo could not be added: ${describeError(error)}`);
          setContent("");
          setPhotoName("");
          setPhotoFile(null);
          setBoardConfirmed(false);
          if (photoRef.current) photoRef.current.value = "";
          onDone();
          return;
        }
      }
      pushToast(
        "success",
        photo
          ? "Symptom and circuit photo recorded. Review the diagnosis context to ask the AI."
          : "Symptom recorded. Status set to broken.",
      );
      setContent("");
      setPhotoName("");
      setPhotoFile(null);
      setBoardConfirmed(false);
      if (photoRef.current) photoRef.current.value = "";
      onDone();
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  return (
    <div className="field">
      <label htmlFor="symptom-expected">What should happen? (optional)</label>
      <textarea id="symptom-expected" value={expected} onChange={(e) => setExpected(e.target.value)} rows={2} />
      <label htmlFor="symptom-input">What happens instead?</label>
      <textarea
        id="symptom-input"
        rows={3}
        value={content}
        onChange={(e) => setContent(e.target.value)}
        placeholder="Display freezes after first refresh"
      />
      <label htmlFor="symptom-change">What changed recently? (optional)</label>
      <input id="symptom-change" value={recentChange} onChange={(e) => setRecentChange(e.target.value)} />
      <div className="field circuit-photo-field">
        <label htmlFor="circuit-photo">Circuit photo (optional)</label>
        <input
          ref={photoRef}
          id="circuit-photo"
          type="file"
          accept="image/jpeg,image/png,image/gif"
          capture="environment"
          onChange={(event) => {
            const file = event.target.files?.[0] ?? null;
            setPhotoFile(file);
            setPhotoName(file?.name ?? "");
            setBoardConfirmed(false);
          }}
        />
        <div className="row">
          {!cameraOpen ? (
            <button type="button" className="ghost" onClick={() => void startCamera()}>Use camera</button>
          ) : (
            <>
              <button type="button" className="primary" onClick={() => void capturePhoto()}>Take photo</button>
              <button type="button" className="ghost" onClick={stopCamera}>Cancel camera</button>
            </>
          )}
          {photoFile && (
            <button type="button" className="ghost" onClick={() => {
              setPhotoFile(null);
              setPhotoName("");
              setBoardConfirmed(false);
              if (photoRef.current) photoRef.current.value = "";
            }}>Remove photo</button>
          )}
        </div>
        {cameraOpen && (
          <div className="camera-stage">
            <video ref={videoRef} className="circuit-camera" autoPlay muted playsInline aria-label="Circuit camera preview" />
            <div className="camera-guide" aria-hidden="true">Place only the complete board and connected peripherals inside this frame</div>
          </div>
        )}
        {cameraError && <p className="small err" role="alert">{cameraError}</p>}
        {photoPreview && <img className="circuit-photo-preview" src={photoPreview} alt="Circuit photo selected for diagnosis" />}
        {photoFile && !photoQuality && !qualityError && <p className="small dim">Checking focus, lighting, contrast, and resolution…</p>}
        {photoQuality && (
          <div className={`callout ${photoQuality.acceptable ? "info" : "warning"}`} role="status">
            <strong>{photoQuality.acceptable ? "Image quality passed" : "Retake recommended"}</strong>
            <p className="small mono">{photoQuality.width}×{photoQuality.height} · focus {photoQuality.edgeScore.toFixed(1)} · contrast {photoQuality.contrast.toFixed(1)}</p>
            {photoQuality.issues.map((issue) => <p key={issue} className="small">{issue}</p>)}
          </div>
        )}
        {qualityError && <p className="small err" role="alert">{qualityError}</p>}
        {photoQuality?.acceptable && (
          <label className="check small">
            <input type="checkbox" checked={boardConfirmed} onChange={(event) => setBoardConfirmed(event.target.checked)} />
            I can clearly see the complete development board, its labels, connected peripherals, and both ends of important wires. No face or private background is needed.
          </label>
        )}
        <p className="small dim">
          {photoName
            ? `${photoName} will be added as wiring evidence.`
            : "Take or choose a clear photo showing the full board, power rails, and wire endpoints."}
          {" "}Nothing is sent to a cloud AI until you review and approve the diagnosis context.
        </p>
      </div>
      <div className="row" style={{ marginTop: 6 }}>
        <button
          className="primary"
          onClick={() => void submit()}
          disabled={addObservation.isPending || uploadEvidence.isPending || !content.trim() || Boolean(photoFile && (!photoQuality?.acceptable || !boardConfirmed))}
        >
          {addObservation.isPending || uploadEvidence.isPending ? "Saving…" : photoName ? "Record symptom & photo" : "Record symptom"}
        </button>
        <button className="ghost" onClick={onDone}>
          Cancel
        </button>
      </div>
    </div>
  );
}

function CheckpointDialog({ projectId, onClose }: { projectId: number; onClose: () => void }) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const createCheckpoint = useCreateCheckpoint(projectId);
  const [jobId, setJobId] = useState<number | null>(null);
  const jobQuery = useJob(jobId);
  const cancelJob = useCancelJob();
  const retryJob = useRetryJob();
  const queryClient = useQueryClient();
  const pushToast = useUiStore((s) => s.pushToast);
  const job = jobQuery.data;

  useEffect(() => {
    if (job?.status !== "completed") return;
    void queryClient.invalidateQueries({ queryKey: ["projects", projectId] });
    pushToast("success", `Checkpoint "${name}" saved.`);
    onClose();
  }, [job?.status, name, onClose, projectId, pushToast, queryClient]);

  const save = async () => {
    if (!name.trim()) return;
    try {
      const queued = await createCheckpoint.mutateAsync({ name: name.trim(), description: description.trim() || undefined });
      setJobId(queued.id);
      pushToast("info", "Checkpoint archive queued locally.");
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  return (
    <div className="dialog-backdrop" role="dialog" aria-modal="true" aria-labelledby="cp-title">
      <div className="dialog">
        <h2 id="cp-title">Save known-good checkpoint</h2>
        <p className="small dim">
          Captures firmware hashes, Git state, pin map, and configuration as an immutable snapshot you can compare. Archive verification checks stored files; it does not verify physical functionality or automatically restore a board
          against later.
        </p>
        <div className="field">
          <label htmlFor="cp-name">Name</label>
          <input
            id="cp-name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Display refreshing correctly"
            autoFocus
          />
        </div>
        <div className="field">
          <label htmlFor="cp-desc">Description (optional)</label>
          <textarea id="cp-desc" rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
        </div>
        {job && (
          <div className={`callout ${job.status === "failed" ? "error" : "info"}`} role="status">
            <strong>Checkpoint job: {job.status}</strong>
            <p className="small">Progress {job.progress}% · attempt {job.attempts} of {job.max_attempts}</p>
            {job.error_message && <p className="small">{job.error_message}</p>}
            {(job.status === "failed" || job.status === "cancelled") && job.attempts < job.max_attempts && (
              <button onClick={() => retryJob.mutate(job.id)} disabled={retryJob.isPending}>Retry</button>
            )}
          </div>
        )}
        <div className="dialog-actions">
          {job?.status === "queued" || job?.status === "running" ? (
            <button className="danger" onClick={() => cancelJob.mutate(job.id)} disabled={cancelJob.isPending}>Cancel job</button>
          ) : (
            <button className="ghost" onClick={onClose}>{job ? "Close" : "Cancel"}</button>
          )}
          {!job && (
            <button className="primary" onClick={() => void save()} disabled={createCheckpoint.isPending || !name.trim()}>
              {createCheckpoint.isPending ? "Queueing…" : "Save checkpoint"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

export function ProjectStatePanel({ state }: { state: ProjectState }) {
  const { project, pins, components } = state;
  const [showSymptomForm, setShowSymptomForm] = useState(false);
  const [showCheckpointDialog, setShowCheckpointDialog] = useState(false);
  const updateProject = useUpdateProject(project.id);
  const pushToast = useUiStore((s) => s.pushToast);

  const markWorking = async () => {
    try {
      await updateProject.mutateAsync({ status: "working" });
      pushToast("success", "Marked as working. You can save a checkpoint now.");
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  const canMarkWorking = !state.active_experiment || state.active_experiment.status === "proposed";

  return (
    <section className="panel panel-state" aria-label="Project state" tabIndex={0}>
      <h2>Project state</h2>
      <div className="workspace-context-links">
        <Link className="button" to={`/projects/${project.id}/settings`}>Edit project and hardware</Link>
        <Link className="button" to={`/projects/${project.id}/setup`}>Review board context setup</Link>
      </div>

      <div className="panel-section">
        <div className="row-between">
          <strong>{project.name}</strong>
          <StatusBadge status={project.status} />
        </div>
        <dl className="readout">
          <dt>Board</dt>
          <dd>{project.board_profile?.name ?? "—"}</dd>
          <dt>Power</dt>
          <dd>{project.power_source ?? "—"}</dd>
          <dt>Serial</dt>
          <dd>{state.serial_connected ? `${project.active_serial_port} @ ${project.baud_rate}` : "not connected"}</dd>
          <dt>Evidence</dt>
          <dd>{state.evidence_count} item(s)</dd>
        </dl>
      </div>

      <div className="panel-section">
        <h3>Symptom</h3>
        {state.latest_symptom ? (
          <>
            <p className="small">{state.latest_symptom.content}</p>
            <p className="small dim mono">{formatTime(state.latest_symptom.created_at)}</p>
          </>
        ) : (
          !showSymptomForm && <p className="small dim">Nothing reported. Working as expected?</p>
        )}
        {showSymptomForm ? (
          <SymptomForm projectId={project.id} onDone={() => setShowSymptomForm(false)} />
        ) : (
          <button className="ghost" onClick={() => setShowSymptomForm(true)}>
            {state.latest_symptom ? "Report another symptom" : "Report a symptom"}
          </button>
        )}
      </div>

      <div className="panel-section">
        <h3>Pin map</h3>
        {pins.length === 0 ? (
          <EmptyState title="No pins recorded." hint="Use Edit project and hardware to add pins so diagnosis can catch wiring mismatches." />
        ) : (
          <table className="pins">
            <thead>
              <tr>
                <th>Signal</th>
                <th>Pin</th>
                <th>OK</th>
              </tr>
            </thead>
            <tbody>
              {pins.map((pin) => (
                <tr key={pin.id}>
                  <td>{pin.signal_name}</td>
                  <td className="pin-number">{pin.board_pin}</td>
                  <td>{pin.verified ? "✓" : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {components.length > 0 && (
          <p className="small dim">
            {components.map((c) => `${c.type}${c.model ? ` (${c.model})` : ""}`).join(", ")}
          </p>
        )}
      </div>

      <div className="panel-section">
        <h3>Known good</h3>
        {state.last_checkpoint ? (
          <p className="small">
            <span className="mono">{state.last_checkpoint.name}</span>
            <br />
            <span className="dim">{formatTime(state.last_checkpoint.created_at)}</span>
          </p>
        ) : (
          <p className="small dim">No checkpoint saved yet.</p>
        )}
        <div className="row">
          {project.status !== "working" && (
            <button onClick={() => void markWorking()} disabled={updateProject.isPending || !canMarkWorking} title={canMarkWorking ? undefined : "Finish or cancel the running test first."}>
              Mark as working
            </button>
          )}
          <button
            className="primary"
            onClick={() => setShowCheckpointDialog(true)}
            disabled={project.status !== "working"}
            title={project.status === "working" ? undefined : "Mark the project as working before saving a checkpoint."}
          >
            Save checkpoint
          </button>
          <Link to={`/projects/${project.id}/checkpoints`} className="button">
            History
          </Link>
        </div>
      </div>

      {showCheckpointDialog && (
        <CheckpointDialog projectId={project.id} onClose={() => setShowCheckpointDialog(false)} />
      )}
    </section>
  );
}
