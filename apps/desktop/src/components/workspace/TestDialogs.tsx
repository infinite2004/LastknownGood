import { useDialogFocus } from "../useDialogFocus";
import { useRef, useState } from "react";
import type { Experiment, HypothesisEffect } from "@shared/api";
import { useCancelExperiment, useCompleteExperiment, useStartExperiment } from "../../api/hooks";
import { RiskBadge } from "../common";
import { describeError } from "../format";
import { useUiStore } from "../../stores/ui";

import { canReviewObservation } from "./observation";

function ObservationPlan({ experiment }: { experiment: Experiment }) {
  return <>
    <p className="small dim">{experiment.rationale || "Manual observation of the recorded context."}</p>
    {experiment.action && <p className="small mono">Action v{experiment.action.version} · {experiment.action.kind.replaceAll("_", " ")} · project revision {experiment.action.project_revision}{experiment.action.target_id != null ? ` · target #${experiment.action.target_id}` : ""}</p>}
    {(experiment.prerequisites?.length ?? 0) > 0 && <div className="callout warning"><strong>Prerequisites</strong><ul>{experiment.prerequisites?.map((item) => <li key={item}>{item}</li>)}</ul></div>}
    <h3 className="small">Manual observation steps</h3>
    <ol>{experiment.instructions.map((step, i) => <li key={i} className="small">{step}</li>)}</ol>
    <p className="small dim"><strong>Observation scope:</strong> {experiment.allowed_changes.join(", ") || "the listed observation only"}. Do not change wiring, components, power, or firmware.</p>
    {experiment.expected_outcomes.length > 0 && <div className="panel-section"><h3>Possible outcomes (not measurements)</h3>{experiment.expected_outcomes.map((item, i) => <p key={i} className="small"><strong>{item.outcome}</strong> · {item.meaning}</p>)}</div>}
  </>;
}

export function StartTestDialog({ experiment, projectId, onClose }: { experiment: Experiment; projectId: number; onClose: () => void }) {
  const inFlight = useRef(false);
  const dialogRef = useDialogFocus(() => { if (!inFlight.current) onClose(); });
  const [confirmed, setConfirmed] = useState(false);
  const [failed, setFailed] = useState(false);
  const startExperiment = useStartExperiment(projectId);
  const pushToast = useUiStore((s) => s.pushToast);
  const allowed = canReviewObservation(experiment, projectId);
  const needsConfirmation = experiment.risk_level === "caution" || experiment.requires_confirmation || Boolean(experiment.power_disconnected);
  const blocked = !allowed || (needsConfirmation && !confirmed) || startExperiment.isPending || failed;
  const start = async () => {
    if (blocked || inFlight.current) return;
    inFlight.current = true;
    try {
      await startExperiment.mutateAsync({ id: experiment.id, confirmCaution: confirmed });
      pushToast("success", "Observation started. Before-state recorded; no physical action performed by the app.");
      onClose();
    } catch (error) {
      setFailed(true);
      pushToast("error", describeError(error));
    } finally { inFlight.current = false; }
  };

  return <div ref={dialogRef} tabIndex={-1} className="dialog-backdrop" role="dialog" aria-modal="true" aria-labelledby="start-title">
    <div className="dialog">
      <div className="row-between"><h2 id="start-title" tabIndex={-1} data-dialog-initial-focus>Review observation</h2><RiskBadge risk={experiment.risk_level}/></div>
      <p><strong>{experiment.title}</strong></p>
      <p className="callout info">Start records the local before-state and opens one manual observation. It does not operate hardware, measure voltage, change code, or automatically undo anything.</p>
      <ObservationPlan experiment={experiment}/>
      {!allowed && <p className="callout error" role="alert">This proposal is blocked, missing typed authorization, or no longer belongs to the active project. Review current context and request a new diagnosis.</p>}
      {allowed && needsConfirmation && <div className="callout warning"><label className="check"><input type="checkbox" checked={confirmed} disabled={startExperiment.isPending || failed} onChange={(e) => setConfirmed(e.target.checked)}/><span>{experiment.power_disconnected ? "I have read the prerequisites and will disconnect board and peripheral power before inspection. The app cannot verify physical power state." : "I have read the caution instructions and will follow the recorded prerequisites."}</span></label></div>}
      {failed && <p role="alert" className="callout warning">Start was not confirmed. Close and review the refreshed workspace before taking any physical action. Do not repeat the request automatically.</p>}
      <div className="dialog-actions"><button className="ghost" disabled={startExperiment.isPending} onClick={onClose}>Not now</button><button className="primary" onClick={() => void start()} disabled={blocked}>{startExperiment.isPending ? "Starting…" : "Start test"}</button></div>
    </div>
  </div>;
}

export function CompleteTestDialog({ experiment, projectId, onClose }: { experiment: Experiment; projectId: number; onClose: () => void }) {
  const inFlight = useRef(false);
  const dialogRef = useDialogFocus(() => { if (!inFlight.current) onClose(); });
  const [outcome, setOutcome] = useState("");
  const [notes, setNotes] = useState("");
  const [effect, setEffect] = useState<HypothesisEffect>("inconclusive");
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [failed, setFailed] = useState(false);
  const completeExperiment = useCompleteExperiment(projectId);
  const cancelExperiment = useCancelExperiment(projectId);
  const pushToast = useUiStore((s) => s.pushToast);
  const busy = completeExperiment.isPending || cancelExperiment.isPending;
  const running = experiment.project_id === projectId && experiment.status === "running";
  const canCancel = experiment.project_id === projectId && (experiment.status === "running" || experiment.status === "result_required");
  const canRecord = running && !busy && !failed && !confirmCancel && Boolean(outcome.trim());
  const complete = async () => {
    if (!canRecord || inFlight.current) return;
    inFlight.current = true;
    try {
      await completeExperiment.mutateAsync({ id: experiment.id, outcome: outcome.trim(), notes: notes.trim() || undefined, hypothesis_effect: effect });
      pushToast("success", "Your reported observation was saved. Review the updated hypothesis before deciding what to do next.");
      onClose();
    } catch (error) { setFailed(true); pushToast("error", describeError(error)); } finally { inFlight.current = false; }
  };
  const cancel = async () => {
    if (!confirmCancel || !canCancel || busy || failed || inFlight.current) return;
    inFlight.current = true;
    try {
      await cancelExperiment.mutateAsync(experiment.id);
      pushToast("info", "Observation cancelled. No result recorded; the app did not reverse any physical changes.");
      onClose();
    } catch (error) { setFailed(true); pushToast("error", describeError(error)); } finally { inFlight.current = false; }
  };
  return <div ref={dialogRef} tabIndex={-1} className="dialog-backdrop" role="dialog" aria-modal="true" aria-labelledby="complete-title">
    <div className="dialog">
      <h2 id="complete-title" tabIndex={-1} data-dialog-initial-focus>Record test result</h2>
      <p className="small dim">{experiment.title} · Record only what you actually observed.</p>
      <p className="callout info">An active observation persists if you close this dialog or reopen the app. Recheck the bench and prerequisites before proceeding. If you did not observe a result, describe what is unknown and select Inconclusive, or cancel.</p>
      {!running && <p className="callout warning" role="alert">This record is not in the running state. Do not submit a duplicate result; review the workspace or explicitly cancel the unresolved observation.</p>}
      <details><summary>Review observation steps and possible outcomes</summary><ObservationPlan experiment={experiment}/></details>
      <fieldset disabled={busy || failed || !running || confirmCancel} style={{border: "none", padding: 0, margin: "12px 0 0"}}>
        <div className="field"><label htmlFor="ct-outcome">What happened?</label><textarea id="ct-outcome" rows={3} maxLength={8000} value={outcome} onChange={(e) => setOutcome(e.target.value)} placeholder="The visible label differs from the recorded pin; no connections changed."/></div>
        <fieldset className="field" style={{border: "none", padding: 0, margin: 0}}><legend className="small dim">Effect on the hypothesis being tested</legend>{([
          ["supports", "Supports this explanation"], ["contradicts", "Contradicts this explanation"], ["inconclusive", "Inconclusive"],
        ] as const).map(([value,label]) => <label className="check" key={value}><input type="radio" name="hypothesis-effect" value={value} checked={effect === value} onChange={() => setEffect(value)}/><span>{label}</span></label>)}</fieldset>
        <p className="small dim">This is your interpretation of the observation, not proof of the cause. Inconclusive is a valid result.</p>
        <div className="field"><label htmlFor="ct-notes">Notes (optional)</label><textarea id="ct-notes" rows={2} value={notes} onChange={(e) => setNotes(e.target.value)}/></div>
      </fieldset>
      {confirmCancel && <div className="callout warning" role="group" aria-label="Confirm cancel observation"><p>Cancel this observation without recording a result? This does not undo any physical action. Recheck the bench before another observation.</p><div className="row"><button className="danger" disabled={busy || failed || !canCancel} onClick={() => void cancel()}>Confirm cancel</button><button disabled={busy || failed} onClick={() => setConfirmCancel(false)}>Keep observation</button></div></div>}
      {failed && <p className="callout warning" role="alert">The updated status is not confirmed. Close and review the refreshed workspace before retrying a result or cancellation.</p>}
      <div className="dialog-actions"><button className="danger" onClick={() => setConfirmCancel(true)} disabled={busy || failed || confirmCancel || !canCancel}>Cancel test</button><button className="ghost" disabled={busy} onClick={onClose}>Close</button><button className="primary" disabled={!canRecord} onClick={() => void complete()}>{completeExperiment.isPending ? "Recording…" : "Record result"}</button></div>
    </div>
  </div>;
}
