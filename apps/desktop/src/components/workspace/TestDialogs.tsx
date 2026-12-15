import { useDialogFocus } from "../useDialogFocus";
import { useState } from "react";
import type { Experiment, HypothesisEffect } from "@shared/api";
import { useCancelExperiment, useCompleteExperiment, useStartExperiment } from "../../api/hooks";
import { RiskBadge } from "../common";
import { describeError } from "../format";
import { useUiStore } from "../../stores/ui";

export function StartTestDialog({
  experiment,
  projectId,
  onClose,
}: {
  experiment: Experiment;
  projectId: number;
  onClose: () => void;
}) {
  const dialogRef = useDialogFocus(onClose);
  const [confirmed, setConfirmed] = useState(false);
  const startExperiment = useStartExperiment(projectId);
  const pushToast = useUiStore((s) => s.pushToast);

  const needsConfirmation = experiment.risk_level === "caution" || experiment.requires_confirmation;

  const start = async () => {
    try {
      await startExperiment.mutateAsync({ id: experiment.id, confirmCaution: confirmed });
      pushToast("success", "Test started. Snapshot of the current state saved so it stays reversible.");
      onClose();
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  return (
    <div ref={dialogRef} tabIndex={-1} className="dialog-backdrop" role="dialog" aria-modal="true" aria-labelledby="start-title">
      <div className="dialog">
        <div className="row-between">
          <h2 id="start-title">Start test</h2>
          <RiskBadge risk={experiment.risk_level} />
        </div>
        <p>
          <strong>{experiment.title}</strong>
        </p>
        <ol>
          {experiment.instructions.map((step, i) => (
            <li key={i} className="small">
              {step}
            </li>
          ))}
        </ol>
        <p className="small dim">
          One change at a time: this test only allows changes to {experiment.allowed_changes.join(", ") || "the listed item"}.
          A before-snapshot is captured automatically so you can undo.
        </p>

        {needsConfirmation && (
          <div className="callout">
            <label className="check">
              <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
              <span>
                I've read the steps, the device will be powered off before I touch anything, and I understand why this
                test is marked caution.
              </span>
            </label>
          </div>
        )}

        <div className="dialog-actions">
          <button className="ghost" onClick={onClose}>
            Not now
          </button>
          <button
            className="primary"
            onClick={() => void start()}
            disabled={startExperiment.isPending || (needsConfirmation && !confirmed)}
          >
            {startExperiment.isPending ? "Starting…" : "Start test"}
          </button>
        </div>
      </div>
    </div>
  );
}

export function CompleteTestDialog({
  experiment,
  projectId,
  onClose,
}: {
  experiment: Experiment;
  projectId: number;
  onClose: () => void;
}) {
  const dialogRef = useDialogFocus(onClose);
  const [outcome, setOutcome] = useState("");
  const [notes, setNotes] = useState("");
  const [effect, setEffect] = useState<HypothesisEffect>("inconclusive");
  const completeExperiment = useCompleteExperiment(projectId);
  const cancelExperiment = useCancelExperiment(projectId);
  const pushToast = useUiStore((s) => s.pushToast);

  const complete = async () => {
    if (!outcome.trim()) return;
    try {
      await completeExperiment.mutateAsync({
        id: experiment.id,
        outcome: outcome.trim(),
        notes: notes.trim() || undefined,
        hypothesis_effect: effect,
      });
      pushToast("success", "Result recorded. Diagnosis updated with what you learned.");
      onClose();
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  const cancel = async () => {
    try {
      await cancelExperiment.mutateAsync(experiment.id);
      pushToast("info", "Test cancelled. Undo any change you made before moving on.");
      onClose();
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  return (
    <div ref={dialogRef} tabIndex={-1} className="dialog-backdrop" role="dialog" aria-modal="true" aria-labelledby="complete-title">
      <div className="dialog">
        <h2 id="complete-title">Record test result</h2>
        <p className="small dim">
          {experiment.title} — every test needs a recorded result before the next one can start.
        </p>

        {experiment.expected_outcomes.length > 0 && (
          <div className="panel-section">
            {experiment.expected_outcomes.map((eo, i) => (
              <p key={i} className="outcome small">
                <span className="mono">{eo.outcome}</span>
                <span className="arrow"> → </span>
                {eo.meaning}
              </p>
            ))}
          </div>
        )}

        <div className="field">
          <label htmlFor="ct-outcome">What happened?</label>
          <textarea
            id="ct-outcome"
            rows={3}
            value={outcome}
            onChange={(e) => setOutcome(e.target.value)}
            placeholder="BUSY wire was on GPIO 26; moved to GPIO 25 and the display refreshed."
            autoFocus
          />
        </div>

        <fieldset className="field" style={{ border: "none", padding: 0, margin: 0 }}>
          <label>Effect on the hypothesis being tested</label>
          {(
            [
              ["supports", "Supports it (confirms the cause)"],
              ["contradicts", "Contradicts it (rules it out)"],
              ["inconclusive", "Inconclusive"],
            ] as const
          ).map(([value, label]) => (
            <label key={value} className="check">
              <input
                type="radio"
                name="hypothesis-effect"
                value={value}
                checked={effect === value}
                onChange={() => setEffect(value)}
              />
              <span>{label}</span>
            </label>
          ))}
        </fieldset>

        <div className="field">
          <label htmlFor="ct-notes">Notes (optional)</label>
          <textarea id="ct-notes" rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
        </div>

        <div className="dialog-actions">
          <button className="danger" onClick={() => void cancel()} disabled={cancelExperiment.isPending}>
            Cancel test
          </button>
          <button className="ghost" onClick={onClose}>
            Close
          </button>
          <button className="primary" onClick={() => void complete()} disabled={completeExperiment.isPending || !outcome.trim()}>
            {completeExperiment.isPending ? "Recording…" : "Record result"}
          </button>
        </div>
      </div>
    </div>
  );
}
