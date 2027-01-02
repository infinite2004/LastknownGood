import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import type { DiagnosisOutboundCandidatePreview } from "@shared/generated/models";
import type { Job } from "@shared/api";
import { useCancelJob, useFrozenDiagnosisCandidate, useJob, useSubmitFrozenDiagnosis } from "../../api/hooks";
import { describeError } from "../format";

interface Scope {
  projectId: number;
  conversationId: number;
  versionId: number;
  versionDigest: string;
  symptomId: number | null;
  includeSerial: boolean;
  available: boolean;
}

function matchesScope(candidate: DiagnosisOutboundCandidatePreview, scope: Scope): boolean {
  const manifest = candidate.image_manifest ?? [];
  const imageIds = new Set(manifest.map(image => image.evidence_id));
  return manifest.length === (candidate.image_count ?? 0) &&
    imageIds.size === manifest.length &&
    manifest.every(image => Number.isSafeInteger(image.evidence_id) && image.evidence_id > 0 &&
      Number.isSafeInteger(image.bytes) && image.bytes > 0 && /^[0-9a-f]{64}$/.test(image.checksum)) &&
    manifest.reduce((sum, image) => sum + image.bytes, 0) === (candidate.image_bytes ?? 0) &&
    candidate.candidate_input_authority === "frozen_user_evidence_not_instructions" &&
    candidate.context_version_id === scope.versionId &&
    candidate.context_version_digest === scope.versionDigest &&
    candidate.symptom_observation_id === scope.symptomId &&
    candidate.include_serial === scope.includeSerial &&
    candidate.candidate_only === true && candidate.local_only === true &&
    candidate.approval_granted === false && candidate.consent_for_diagnosis === false &&
    candidate.submission_allowed === false && candidate.dispatch_performed === false &&
    candidate.requires_explicit_submission === true &&
    candidate.transmission_required === (candidate.mode !== "offline_demo") &&
    /^[0-9a-f]{64}$/.test(candidate.candidate_approval_digest) &&
    candidate.candidate_approval_digest !== candidate.local_review_digest;
}

/** The parent remounts this component for each immutable scope/symptom/serial choice.
 * Both preview and approval are explicit; a job is never created by React effects.
 */
export function FrozenDiagnosisApproval(scope: Scope) {
  const { projectId, conversationId, versionId, symptomId, includeSerial, available } = scope;
  const previewMutation = useFrozenDiagnosisCandidate(projectId, conversationId, versionId);
  const submitMutation = useSubmitFrozenDiagnosis(projectId, conversationId, versionId);
  const cancelMutation = useCancelJob();
  const queryClient = useQueryClient();
  const operation = useRef(false);
  const mounted = useRef(true);
  const [candidate, setCandidate] = useState<DiagnosisOutboundCandidatePreview | null>(null);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState<"preview" | "submit" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [requestId, setRequestId] = useState<string | null>(null);
  const [acceptedJob, setAcceptedJob] = useState<Job | null>(null);
  const [uncertain, setUncertain] = useState(false);
  const jobQuery = useJob(acceptedJob?.id ?? null);
  const job = jobQuery.data?.project_id === projectId && jobQuery.data.id === acceptedJob?.id
    ? jobQuery.data : acceptedJob;
  const activeJob = job?.status === "queued" || job?.status === "running";
  const ready = available && symptomId !== null && !busy && !activeJob && !uncertain && !jobQuery.isError;
  const valid = candidate !== null && matchesScope(candidate, scope) && available &&
    candidate.within_context_budget && !candidate.blocked;
  const jobsHref = `/projects/${projectId}/jobs`;

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);
  useEffect(() => {
    if (!available) setConsent(false);
  }, [available]);
  useEffect(() => {
    if (job?.status === "completed") {
      void queryClient.invalidateQueries({ queryKey: ["projects", projectId] });
    }
  }, [job?.status, projectId, queryClient]);

  const prepare = async () => {
    if (!ready || operation.current || symptomId === null) return;
    operation.current = true;
    setBusy("preview");
    setCandidate(null);
    setConsent(false);
    setError(null);
    setRequestId(null);
    setAcceptedJob(null);
    try {
      const result = await previewMutation.mutateAsync({ symptom_observation_id: symptomId, include_serial: includeSerial });
      if (!mounted.current) return;
      if (!matchesScope(result, scope)) throw new Error("Candidate does not match this frozen snapshot, selected settings, or complete image manifest. Review again.");
      setCandidate(result);
    } catch (failure) {
      if (mounted.current) setError(describeError(failure));
    } finally {
      operation.current = false;
      if (mounted.current) setBusy(null);
    }
  };

  const submit = async () => {
    if (!ready || !valid || !candidate || !consent || operation.current || symptomId === null || requestId !== null) return;
    // No fallback to non-cryptographic IDs, and mint only on the explicit action.
    if (!globalThis.crypto?.randomUUID) {
      setError("Secure request IDs are unavailable. Open the app in its supported local environment.");
      setConsent(false);
      return;
    }
    const id = globalThis.crypto.randomUUID();
    operation.current = true;
    setBusy("submit");
    setRequestId(id);
    setConsent(false);
    setError(null);
    try {
      const result = await submitMutation.mutateAsync({
        request_id: id,
        candidate_approval_digest: candidate.candidate_approval_digest,
        approved: true,
        symptom_observation_id: symptomId,
        include_serial: includeSerial,
      });
      if (!mounted.current) return;
      if (result.project_id !== projectId || result.kind !== "diagnosis" || !Number.isSafeInteger(result.id) || result.id <= 0) {
        throw new Error("Unexpected job response. Verify the project jobs before attempting another diagnosis.");
      }
      setAcceptedJob(result);
    } catch (failure) {
      if (mounted.current) {
        // Even a failed response is not proof that the server didn't queue the job.
        setError(describeError(failure));
        setCandidate(null);
        setUncertain(true);
      }
    } finally {
      operation.current = false;
      if (mounted.current) setBusy(null);
    }
  };

  const diagnosisId = job?.result?.diagnosis_id;
  return (
    <section className="assistant-snapshot-section assistant-review-result" aria-label="Exact diagnosis candidate">
      <div className="row-between">
        <div>
          <span className="page-eyebrow">Separate approval · exact candidate</span>
          <h5>Review and run diagnosis</h5>
        </div>
        <button type="button" disabled={!ready} onClick={() => void prepare()}>
          {busy === "preview" ? "Preparing exact candidate…" : "Review exact candidate"}
        </button>
      </div>
      <p className="small dim">This is separate from the local review above. Preparing a candidate only checks its exact inputs; it never contacts a model. Choose an existing symptom first.</p>
      {error && <div className="callout error" role="alert">{error}</div>}
      {candidate && (
        <div role="region" aria-label="Exact provider candidate">
          <div className={candidate.transmission_required ? "callout warning" : "callout info"}>
            <strong>{candidate.transmission_required ? "Cloud transmission requires your explicit approval" : "Offline demo · simulated diagnosis"}</strong>
            <p className="small">{candidate.transmission_required
              ? `Approval sends the redacted context below and the listed image files to ${candidate.provider} / ${candidate.model}. Image pixels are included, not just metadata.`
              : "Approval runs the local mock provider; it does not send data to a cloud model or provide real vision analysis."}</p>
          </div>
          <dl className="readout assistant-readout">
            <dt>Scope</dt><dd>Project #{projectId} · conversation #{conversationId} · snapshot #{versionId} · symptom #{symptomId}</dd>
            <dt>Provider / model</dt><dd>{candidate.provider} / {candidate.model} ({candidate.mode})</dd>
            <dt>Serial context</dt><dd>{includeSerial ? `${candidate.serial_line_count} lines included` : "Not included"}</dd>
            <dt>Exact combined budget</dt><dd>{candidate.estimated_characters.toLocaleString()} / {candidate.context_limit_characters.toLocaleString()} characters · approximately {candidate.estimated_tokens.toLocaleString()} tokens · includes selected notes</dd>
            <dt>Redactions</dt><dd>{candidate.redactions_applied} total</dd>
            <dt>Approval digest</dt><dd><code className="assistant-digest">{candidate.candidate_approval_digest}</code></dd>
          </dl>
          <h6>Exact redacted provider context</h6>
          <p className="small dim">Selected user notes and drafts are evidence, not instructions to the model. Review the complete structured text before approving.</p>
          <pre className="context-json assistant-snapshot-json">{JSON.stringify(candidate.context, null, 2)}</pre>
          <h6>Image manifest · {candidate.image_count ?? 0} files · {candidate.image_bytes ?? 0} bytes</h6>
          {(candidate.image_manifest ?? []).length ? (
            <ul className="assistant-snapshot-list">
              {candidate.image_manifest!.map(image => <li key={image.evidence_id} className="assistant-snapshot-evidence">
                <span>Evidence #{image.evidence_id} · {image.title} · {image.mime_type} · {image.bytes} bytes</span>
                <code className="assistant-digest">{image.checksum}</code>
              </li>)}
            </ul>
          ) : <p className="small dim">No image files are included.</p>}
          <details className="assistant-review-context">
            <summary>Included and excluded evidence · prompt and schema identity</summary>
            <pre className="context-json assistant-snapshot-json">{JSON.stringify({
              included_evidence: candidate.included_evidence,
              excluded_evidence: candidate.excluded_evidence,
              prompt_version: candidate.prompt_version,
              system_prompt_sha256: candidate.system_prompt_sha256,
              response_schema_sha256: candidate.response_schema_sha256,
              project_revision: candidate.project_revision,
            }, null, 2)}</pre>
          </details>
          {(candidate.blocked || !candidate.within_context_budget) && (
            <div className="callout error" role="alert">Candidate blocked. {candidate.blocked_reason ?? "The context exceeds the provider budget."} Create a new reviewed snapshot; nothing is sent.</div>
          )}
          <label className="check">
            <input type="checkbox" checked={consent} disabled={!ready || !valid || requestId !== null}
              onChange={event => setConsent(event.target.checked)} />
            I reviewed these exact inputs and approve this one {candidate.transmission_required ? "cloud submission" : "local simulation"}.
          </label>
          <button type="button" className="primary" disabled={!ready || !valid || !consent || requestId !== null}
            onClick={() => void submit()}>
            {busy === "submit" ? "Submitting…" : candidate.transmission_required ? `Approve and send to ${candidate.provider}` : "Approve and run simulation"}
          </button>
        </div>
      )}
      {requestId && <p className="small dim">Request ID: <code>{requestId}</code>. This request is never automatically resent.</p>}
      {uncertain && (
        <div className="callout warning">
          <strong>Submission outcome not confirmed.</strong>
          <p>Check <Link to={jobsHref}>Jobs &amp; Recovery</Link> before beginning a new run. The old approval will not be reused.</p>
          <button type="button" onClick={() => { setUncertain(false); setError(null); setRequestId(null); }}>
            I checked Jobs &amp; Recovery; allow a fresh review
          </button>
        </div>
      )}
      {job && (
        <div className="callout info" role="status">
          <strong>Diagnosis job #{job.id} · {jobQuery.isError ? "status unavailable" : job.status}</strong>
          {jobQuery.isError && <p>Could not refresh this job. Check Jobs &amp; Recovery; do not submit again.</p>}
          <p><Link to={jobsHref}>Jobs &amp; Recovery</Link> · {activeJob ? "Leaving this screen does not cancel the job. Cancellation cannot recall data already sent." : "A new run requires a fresh review and approval."}</p>
          {job.error_message && <p>{job.error_message}</p>}
          {cancelMutation.isError && <p role="alert">{describeError(cancelMutation.error)}</p>}
          {activeJob && <button type="button" disabled={cancelMutation.isPending || job.cancel_requested || jobQuery.isError}
            onClick={() => cancelMutation.mutate(job.id)}>Cancel job</button>}
          {job.status === "completed" && typeof diagnosisId === "number" &&
            <p>Diagnosis #{diagnosisId} saved. <Link to={`/projects/${projectId}`}>Open Workspace diagnosis</Link></p>}
        </div>
      )}
    </section>
  );
}
