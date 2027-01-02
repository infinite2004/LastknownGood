import { snapshotPath } from "../snapshotRoutes";
import { Link } from "react-router-dom";
import type { DiagnosisProvenance } from "@shared/generated/models";
import { useDialogFocus } from "../useDialogFocus";
import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import type { DiagnosisContextPreview, Experiment, Hypothesis, ProjectState } from "@shared/api";
import { useCancelJob, useDiagnosisPreview, useJob, useRequestDiagnosis, useRetryJob } from "../../api/hooks";
import { request } from "../../api/client";
import { EmptyState, RiskBadge } from "../common";
import { describeError, formatTime } from "../format";
import { useUiStore } from "../../stores/ui";
import { CompleteTestDialog, StartTestDialog } from "./TestDialogs";
import { canReviewObservation } from "./observation";

function CitationLink({ id, label, provenance }: { id: number; label: string; provenance?: DiagnosisProvenance | null }) {
  const projectScope = useUiStore((s) => s.projectScope);
  const selectEvidence = useUiStore((s) => s.selectEvidence);
  const item = provenance?.citations?.find((citation) => citation.evidence_id === id);
  const canOpen = provenance?.project_id === projectScope && item?.reviewed &&
    item.availability !== "unavailable" && item.checksum_matches_review !== false;
  const name = `${label} #${id}`;
  return (
    <div className="small evidence-line">
      {canOpen ? <button type="button" onClick={() => {
        if (useUiStore.getState().projectScope === provenance?.project_id) selectEvidence(id);
      }}>{name}</button> : <span>{name}</span>}
      {" · "}{!item?.reviewed ? "Not verified in reviewed context" :
        item.availability === "removed" ? "Removed · historical record only" :
        item.availability === "unavailable" ? "Unavailable in this project" :
        item.checksum_matches_review === false ? "Changed since review · unavailable for citation navigation" : "Local evidence record"}
      {item?.availability === "current" && item.currently_included === false && " · now excluded from new diagnoses"}
    </div>
  );
}

function reviewedProvenance(state: ProjectState): DiagnosisProvenance | null {
  const provenance = state.diagnosis_provenance;
  return provenance?.project_id === state.project.id && provenance.diagnosis_id === state.latest_diagnosis?.id ? provenance : null;
}

export function HypothesisCard({ hypothesis, provenance }: { hypothesis: Hypothesis; provenance?: DiagnosisProvenance | null }) {
  return (
    <article className="hypothesis" aria-label={`Hypothesis ${hypothesis.rank}`}>
      <header>
        <span className="rank">#{hypothesis.rank}</span>
        <strong>{hypothesis.cause}</strong>
        <span className={`badge ${hypothesis.status === "confirmed" ? "working" : hypothesis.status === "rejected" ? "broken" : "setup"}`}>
          {hypothesis.status}
        </span>
      </header>
      <p className="small dim">Ranked explanation · model scores are not calibrated probabilities.</p>
      {(hypothesis.supporting_evidence_ids ?? []).map((id) => <CitationLink key={`support-${id}`} id={id} label="Supporting evidence" provenance={provenance} />)}
      {(hypothesis.contradicting_evidence_ids ?? []).map((id) => <CitationLink key={`contra-${id}`} id={id} label="Contradicting evidence" provenance={provenance} />)}
      {(hypothesis.uncertainties ?? []).map((line, i) => <p key={`unknown-${i}`} className="small">Unknown: {line}</p>)}
      {hypothesis.supporting_evidence.map((line, i) => (
        <p key={`s${i}`} className="evidence-line">
          {line}
        </p>
      ))}
      {hypothesis.contradicting_evidence.map((line, i) => (
        <p key={`c${i}`} className="evidence-line contra">
          {line}
        </p>
      ))}
    </article>
  );
}

function NextTestCard({ experiment, projectId }: { experiment: Experiment; projectId: number }) {
  const [showStart, setShowStart] = useState(false);
  const [showComplete, setShowComplete] = useState(false);

  const isProposed = experiment.status === "proposed";
  const isRunning = experiment.status === "running" || experiment.status === "result_required";

  return (
    <div className="next-test">
      <div className="row-between">
        <h3>{isRunning ? "Observation awaiting result" : "Next test"}</h3>
        <RiskBadge risk={experiment.risk_level} />
      </div>
      <strong>{experiment.title}</strong>
      {isRunning && <div className="callout info"><strong>Saved active observation</strong><p className="small">{experiment.started_at ? `Started ${formatTime(experiment.started_at)}. ` : ""}{experiment.before_state_recorded ? "Before-state recorded. " : ""}{experiment.confirmation_acknowledged_at ? "Caution acknowledged (not verified by hardware). " : ""}If resuming after an interruption, recheck prerequisites and report only what was actually observed. No physical action runs in the app.</p></div>}
      {experiment.action && <p className="small dim">Action contract v{experiment.action.version} · {experiment.action.kind} · backend-defined observation</p>}
      {experiment.power_disconnected && <p className="callout warning">Disconnect all board and peripheral power first. Inspection only; do not change connections.</p>}
      {experiment.rationale && <p className="small dim">{experiment.rationale}</p>}

      <ol>
        {experiment.instructions.map((step, i) => (
          <li key={i}>{step}</li>
        ))}
      </ol>

      {experiment.allowed_changes.length > 0 && (
        <p className="small dim">Observation scope: {experiment.allowed_changes.join(", ")}</p>
      )}

      {experiment.expected_outcomes.length > 0 && (
        <div>
          {experiment.expected_outcomes.map((outcome, i) => (
            <p key={i} className="outcome small">
              <span className="mono">{outcome.outcome}</span>
              <span className="arrow"> → </span>
              {outcome.meaning}
            </p>
          ))}
        </div>
      )}

      <div className="test-actions">
        {isProposed && (
          <button className="primary" onClick={() => setShowStart(true)} disabled={!canReviewObservation(experiment, projectId)}>
            Review observation
          </button>
        )}
        {isRunning && (
          <button className="primary" onClick={() => setShowComplete(true)}>
            Record result
          </button>
        )}
      </div>

      {isProposed && !canReviewObservation(experiment, projectId) && <p className="small callout warning">Fresh typed authorization is required before this observation can start.</p>}
      {showStart && (
        <StartTestDialog experiment={experiment} projectId={projectId} onClose={() => setShowStart(false)} />
      )}
      {showComplete && (
        <CompleteTestDialog experiment={experiment} projectId={projectId} onClose={() => setShowComplete(false)} />
      )}
    </div>
  );
}

function ContextPreviewDialog({
  initial,
  projectId,
  onClose,
}: {
  initial: DiagnosisContextPreview;
  projectId: number;
  onClose: () => void;
}) {
  const requestId = useRef(crypto.randomUUID());
  const dialogRef = useDialogFocus(onClose);
  const [preview, setPreview] = useState(initial);
  const [approved, setApproved] = useState(false);
  const previewRequest = useDiagnosisPreview(projectId);
  const diagnosisRequest = useRequestDiagnosis(projectId);
  const [jobId, setJobId] = useState<number | null>(null);
  const jobQuery = useJob(jobId);
  const cancelJob = useCancelJob();
  const retryJob = useRetryJob();
  const queryClient = useQueryClient();
  const pushToast = useUiStore((s) => s.pushToast);
  const job = jobQuery.data;
  const imageCount = preview.image_count ?? 0;
  const imageBytes = preview.image_bytes ?? 0;
  const providerLabel = {
    anthropic: "Anthropic",
    openai: "OpenAI",
    gemini: "Gemini",
    mock: "Offline Demo",
  }[preview.provider] ?? preview.provider;

  useEffect(() => {
    if (job?.status !== "completed") return;
    void queryClient.invalidateQueries({ queryKey: ["projects", projectId] });
    pushToast(
      "success",
      preview.transmission_required
        ? "Approved context sent. Diagnosis complete."
        : "Simulated offline diagnosis complete. No context left this Mac.",
    );
    onClose();
  }, [job?.status, onClose, preview.transmission_required, projectId, pushToast, queryClient]);

  const selectedIds = preview.included_evidence.map((item) => item.id);
  const allEvidence = [...preview.included_evidence, ...preview.excluded_evidence].sort((a, b) => a.id - b.id);

  const refresh = async (includedEvidenceIds: number[], includeSerial: boolean) => {
    try {
      const next = await previewRequest.mutateAsync({ included_evidence_ids: includedEvidenceIds, include_serial: includeSerial });
      setPreview(next);
      requestId.current = crypto.randomUUID();
      setApproved(false);
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  const run = async () => {
    try {
      const queued = await diagnosisRequest.mutateAsync({
        request_id: requestId.current,
        included_evidence_ids: selectedIds,
        include_serial: preview.include_serial,
        preview_digest: preview.preview_digest,
        approved_for_cloud: preview.transmission_required ? approved : false,
      });
      setJobId(queued.id);
      pushToast("info", "Diagnosis queued locally. You can cancel while it runs.");
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  const switchOfflineAndRetry = async () => {
    if (!job) return;
    try {
      await request<void>("/settings/ai/mode", { method: "PUT", body: JSON.stringify({ mode: "offline_demo" }) });
      await retryJob.mutateAsync(job.id);
      pushToast("info", "Switched to Offline Demo Mode and queued a simulated retry.");
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  return (
    <div ref={dialogRef} tabIndex={-1} className="dialog-backdrop" role="dialog" aria-modal="true" aria-labelledby="context-preview-title">
      <div className="dialog context-preview-dialog">
        <h2 id="context-preview-title">Review exact diagnosis context</h2>
        <div className={`callout ${preview.transmission_required ? "" : "info"}`}>
          <strong>{preview.transmission_required ? `${providerLabel} Cloud Mode` : "Offline Demo Mode — simulated"}</strong>
          <p className="small">
            {preview.transmission_required
              ? `The exact JSON shown below and ${imageCount} listed image file(s) (${imageBytes.toLocaleString()} bytes) will be sent only after you approve.`
              : "This deterministic mock diagnosis runs locally. Nothing is transmitted, and image pixels are not analyzed."}
          </p>
        </div>

        <h3>Included evidence</h3>
        {allEvidence.length === 0 ? (
          <p className="small dim">No uploaded evidence is available.</p>
        ) : (
          allEvidence.map((item) => (
            <label key={item.id} className="check small">
              <input
                type="checkbox"
                checked={item.included}
                onChange={(event) => {
                  const nextIds = event.target.checked
                    ? [...selectedIds, item.id]
                    : selectedIds.filter((id) => id !== item.id);
                  void refresh(nextIds, preview.include_serial);
                }}
                disabled={previewRequest.isPending || (!item.included && item.reason === "Excluded in the evidence settings.")}
              />
              <span>
                {item.title} · {item.extraction_status.replaceAll("_", " ")}
                {item.truncated ? " · truncated" : ""}
                {item.reason ? ` — ${item.reason}` : ""}
              </span>
            </label>
          ))
        )}
        <label className="check small">
          <input
            type="checkbox"
            checked={preview.include_serial}
          disabled={previewRequest.isPending}
            onChange={(event) => void refresh(selectedIds, event.target.checked)}
          />
          Include {preview.serial_line_count} recent serial line(s)
        </label>

        <p className="small dim">
          {preview.redactions_applied} secret redaction(s) · approximately {preview.estimated_characters.toLocaleString()} characters / {preview.estimated_tokens.toLocaleString()} tokens
          {preview.transmission_required
            ? ` · budget ${preview.context_limit_characters.toLocaleString()} characters${preview.within_context_budget ? "" : " · OVER BUDGET"}`
            : ""}
        </p>
        <details>
          <summary>Exact structured context</summary>
          <pre className="context-json">{JSON.stringify(preview.context, null, 2)}</pre>
        </details>

        {preview.transmission_required && (
          <label className="check callout">
            <input type="checkbox" checked={approved} onChange={(event) => setApproved(event.target.checked)} />
            I approve sending exactly the context shown above and {imageCount} listed image file(s) to {preview.provider}/{preview.model}.
          </label>
        )}
        {job && (
          <div className={`callout ${job.status === "failed" ? "error" : "info"}`} role="status">
            <strong>Diagnosis job: {job.status}</strong>
            <p className="small">Progress {job.progress}% · attempt {job.attempts} of {job.max_attempts}</p>
            {job.error_message && <p className="small">{job.error_message}</p>}
            {(job.status === "failed" || job.status === "cancelled") && job.attempts < job.max_attempts && (
              <div className="row">
                <button onClick={() => retryJob.mutate(job.id)} disabled={retryJob.isPending}>Retry</button>
                <button onClick={() => void switchOfflineAndRetry()} disabled={retryJob.isPending}>Switch to Offline Demo & retry</button>
              </div>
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
            <button
              className="primary"
              onClick={() => void run()}
              disabled={diagnosisRequest.isPending || previewRequest.isPending || !preview.within_context_budget || (preview.transmission_required && !approved)}
            >
              {diagnosisRequest.isPending
                ? "Queueing…"
                : preview.transmission_required
                  ? "Approve and send"
                  : "Run simulated diagnosis locally"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

export function DiagnosisPanel({ state }: { state: ProjectState }) {
  const projectId = state.project.id;
  const diagnosis = state.latest_diagnosis;
  const provenance = reviewedProvenance(state);
  const experiment = state.active_experiment;
  const finished = state.latest_finished_experiment?.project_id === projectId ? state.latest_finished_experiment : null;
  const previewRequest = useDiagnosisPreview(projectId);
  const [preview, setPreview] = useState<DiagnosisContextPreview | null>(null);
  const pushToast = useUiStore((s) => s.pushToast);

  const reviewDiagnosis = async () => {
    try {
      setPreview(await previewRequest.mutateAsync({}));
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  const testIsActive = experiment && (experiment.status === "running" || experiment.status === "result_required");
  const canDiagnose = state.allowed_workflow_events.includes("diagnosis_requested");
  const needsNewSymptom = state.project.workflow_state === "checkpoint_saved" && !canDiagnose;

  return (
    <section className="panel panel-diagnosis" aria-label="Diagnosis" tabIndex={0}>
      <div className="diagnosis-heading">
        <h2>Diagnosis</h2>
        <button
          onClick={() => void reviewDiagnosis()}
          disabled={previewRequest.isPending || !state.latest_symptom || Boolean(testIsActive) || !canDiagnose}
          title={
            !state.latest_symptom
              ? "Report a symptom first so there's something to diagnose."
              : testIsActive
                ? "Record the running test's result before re-diagnosing."
                : needsNewSymptom
                  ? "Report a new symptom to reopen this known-good checkpoint before diagnosing."
                  : !canDiagnose
                    ? "Complete or cancel the current workflow step before diagnosing."
                : undefined
          }
        >
          {previewRequest.isPending ? "Preparing preview…" : diagnosis ? "Review & re-run" : "Review context & diagnose"}
        </button>
      </div>

      {needsNewSymptom && (
        <div className="callout info">
          <strong>This project is saved as known good.</strong>
          <p className="small">Report a new symptom in Project state to reopen it before requesting another diagnosis.</p>
        </div>
      )}

      {!diagnosis && (
        <EmptyState
          title="No diagnosis yet."
          hint="Report a symptom, connect serial or add evidence, then run diagnosis to get ranked hypotheses and one safe next test."
        />
      )}

      {diagnosis && (
        <>
          <div className="panel-section">
            <p className="small">{diagnosis.summary}</p>
            <p className="kv-inline">
              {diagnosis.model_provider} · {diagnosis.model_name} · prompt {diagnosis.prompt_version}
            </p>
            <p className="small dim">Diagnosis #{diagnosis.id} · {formatTime(diagnosis.created_at)}</p>
            {provenance && (
              <div className="section-gap" aria-label="Diagnosis provenance">
                {provenance.reviewed_revision != null && <p className="small">
                  Reviewed project revision {provenance.reviewed_revision} · current revision {provenance.current_revision}
                  {provenance.reviewed_revision !== provenance.current_revision && <strong> · Historical context; project has changed</strong>}
                </p>}
                {provenance.context_version_id != null && provenance.conversation_id != null && (
                  <p className="small">Frozen conversation #{provenance.conversation_id} · context version #{provenance.context_version_id}
                    {" · "}<Link to={snapshotPath(projectId, provenance.conversation_id, provenance.context_version_id, provenance.context_version_digest)}>Open exact saved context</Link>
                    {provenance.context_version_digest && <span className="mono"> · SHA-256 {provenance.context_version_digest.slice(0, 12)}…</span>}
                    {provenance.job_id != null && <> · <Link to={`/projects/${projectId}/jobs`}>Job #{provenance.job_id} in Jobs &amp; Recovery</Link></>}
                  </p>
                )}
                {provenance.citations?.some((item) => item.reviewed) && (
                  <details><summary>Evidence included in this diagnosis review</summary>
                    {provenance.citations?.filter((item) => item.reviewed).map((item) =>
                      <CitationLink key={item.evidence_id} id={item.evidence_id} label="Reviewed evidence" provenance={provenance} />)}
                  </details>
                )}
              </div>
            )}
            {diagnosis.model_provider === "mock" && (
              <div className="callout info"><strong>Simulated offline diagnosis.</strong> No context was sent to a cloud model.</div>
            )}
          </div>

          {(diagnosis.visual_inspection.image_evidence_ids.length > 0 || diagnosis.visual_inspection.quality !== "not_analyzed") && (
            <div className="panel-section visual-inspection">
              <div className="row-between">
                <h3>Visual inspection</h3>
                <span className={`badge ${diagnosis.visual_inspection.quality === "usable" ? "working" : diagnosis.visual_inspection.quality === "unusable" ? "broken" : "setup"}`}>
                  {diagnosis.visual_inspection.quality.replaceAll("_", " ")}
                </span>
              </div>
              {diagnosis.visual_inspection.quality === "not_analyzed" ? (
                <p className="small dim">Offline Demo saved the photo locally but did not inspect its pixels.</p>
              ) : diagnosis.visual_inspection.board_detected ? (
                <p className="small">
                  <strong>Board:</strong> {diagnosis.visual_inspection.board_name ?? "Development board (exact model unclear)"}
                  {" · visual estimate; confirm the model label"}
                </p>
              ) : (
                <div className="callout warning"><strong>No development board was reliably recognized.</strong></div>
              )}
              {diagnosis.visual_inspection.image_evidence_ids.map((id) =>
                <CitationLink key={id} id={id} label="Image reference" provenance={provenance} />)}
              {diagnosis.visual_inspection.peripherals.length > 0 && (
                <div>
                  <strong className="small">Visible peripherals</strong>
                  <ul>
                    {diagnosis.visual_inspection.peripherals.map((peripheral, index) => (
                      <li key={`${peripheral.name}-${index}`} className="small">
                        {peripheral.name}{peripheral.model_candidate ? ` (${peripheral.model_candidate})` : ""}
                        {peripheral.connection ? ` — ${peripheral.connection}` : ""}
                        {" · model estimate"}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {diagnosis.visual_inspection.observed_connections.length > 0 && (
                <div>
                  <strong className="small">Connections visible end-to-end</strong>
                  <ul>{diagnosis.visual_inspection.observed_connections.map((connection) => <li key={connection} className="small">{connection}</li>)}</ul>
                </div>
              )}
              {diagnosis.visual_inspection.uncertainties.length > 0 && (
                <div className="callout info">
                  <strong>Visual uncertainties</strong>
                  <ul>{diagnosis.visual_inspection.uncertainties.map((item) => <li key={item} className="small">{item}</li>)}</ul>
                </div>
              )}
              {diagnosis.visual_inspection.retake_guidance.length > 0 && (
                <div className="callout warning">
                  <strong>Retake the circuit photo</strong>
                  <ul>{diagnosis.visual_inspection.retake_guidance.map((item) => <li key={item} className="small">{item}</li>)}</ul>
                </div>
              )}
            </div>
          )}

          <div className="panel-section">
            <h3>Hypotheses</h3>
            {diagnosis.hypotheses.map((h) => (
              <HypothesisCard key={h.id} hypothesis={h} provenance={provenance} />
            ))}
          </div>

          {experiment && experiment.status !== "completed" && experiment.status !== "cancelled" && (
            <NextTestCard key={experiment.id} experiment={experiment} projectId={projectId} />
          )}

          {diagnosis.missing_information.length > 0 && (
            <div className="callout info">
              <strong>Would help the diagnosis:</strong>
              <ul>
                {diagnosis.missing_information.map((item, i) => (
                  <li key={i} className="small">
                    {item}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {diagnosis.warnings.map((warning, i) => (
            <div key={i} className="callout" role="alert">
              {warning}
            </div>
          ))}
        </>
      )}
      {finished && <section className="panel-section" aria-label="Last recorded observation">
        <h3>Last recorded observation</h3>
        <strong>{finished.title}</strong> <span className="badge">{finished.status}</span>
        {finished.recorded_result ? <><p className="small dim">User-reported result · {formatTime(finished.recorded_result.recorded_at)} · {finished.recorded_result.hypothesis_effect}</p><p className="assistant-message-content">{finished.recorded_result.outcome}</p>{finished.recorded_result.notes && <p className="small dim assistant-message-content">Notes: {finished.recorded_result.notes}</p>}<p className="small dim">{finished.recorded_result.after_state_recorded ? "Local after-state recorded. " : ""}This is a recorded observation, not a verified electrical measurement.</p></> : <p className="small dim">No result recorded. Cancellation does not undo physical work.</p>}
      </section>}
      {preview && <ContextPreviewDialog initial={preview} projectId={projectId} onClose={() => setPreview(null)} />}
    </section>
  );
}
