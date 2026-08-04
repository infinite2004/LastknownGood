import { useEffect, useState } from "react";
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
} from "../../api/hooks";
import { EmptyState, StatusBadge } from "../common";
import { describeError, formatTime } from "../format";
import { useUiStore } from "../../stores/ui";

function SymptomForm({ projectId, onDone }: { projectId: number; onDone: () => void }) {
  const [content, setContent] = useState("");
  const addObservation = useAddObservation(projectId);
  const pushToast = useUiStore((s) => s.pushToast);

  const submit = async () => {
    if (!content.trim()) return;
    try {
      await addObservation.mutateAsync({ type: "symptom", content: content.trim() });
      pushToast("success", "Symptom recorded. Status set to broken.");
      setContent("");
      onDone();
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  return (
    <div className="field">
      <label htmlFor="symptom-input">What's going wrong?</label>
      <textarea
        id="symptom-input"
        rows={3}
        value={content}
        onChange={(e) => setContent(e.target.value)}
        placeholder="Display freezes after first refresh"
      />
      <div className="row" style={{ marginTop: 6 }}>
        <button className="primary" onClick={() => void submit()} disabled={addObservation.isPending || !content.trim()}>
          Record symptom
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
          Captures firmware hashes, git state, pin map, and configuration as an immutable snapshot you can compare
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
    <section className="panel panel-state" aria-label="Project state">
      <h2>Project state</h2>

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
          <EmptyState title="No pins recorded." hint="Add pins in project setup so diagnosis can catch wiring mismatches." />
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
