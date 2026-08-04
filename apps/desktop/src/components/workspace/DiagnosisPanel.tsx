import { useState } from "react";
import type { Experiment, Hypothesis, ProjectState } from "@shared/api";
import { useRequestDiagnosis } from "../../api/hooks";
import { EmptyState, RiskBadge, describeError } from "../common";
import { useUiStore } from "../../stores/ui";
import { CompleteTestDialog, StartTestDialog } from "./TestDialogs";

function HypothesisCard({ hypothesis }: { hypothesis: Hypothesis }) {
  const pct = Math.round(hypothesis.confidence * 100);
  return (
    <article className="hypothesis" aria-label={`Hypothesis ${hypothesis.rank}`}>
      <header>
        <span className="rank">#{hypothesis.rank}</span>
        <strong>{hypothesis.cause}</strong>
        <span className={`badge ${hypothesis.status === "confirmed" ? "working" : hypothesis.status === "rejected" ? "broken" : "setup"}`}>
          {hypothesis.status}
        </span>
      </header>
      <div className="confidence-bar" role="meter" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Confidence">
        <div style={{ width: `${pct}%` }} />
      </div>
      <p className="small dim mono">{pct}% confidence</p>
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
        <h3>{isRunning ? "Test in progress" : "Next test"}</h3>
        <RiskBadge risk={experiment.risk_level} />
      </div>
      <strong>{experiment.title}</strong>
      {experiment.rationale && <p className="small dim">{experiment.rationale}</p>}

      <ol>
        {experiment.instructions.map((step, i) => (
          <li key={i}>{step}</li>
        ))}
      </ol>

      {experiment.allowed_changes.length > 0 && (
        <p className="small dim">Change only: {experiment.allowed_changes.join(", ")}</p>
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
          <button className="primary" onClick={() => setShowStart(true)}>
            Start test
          </button>
        )}
        {isRunning && (
          <button className="primary" onClick={() => setShowComplete(true)}>
            Record result
          </button>
        )}
      </div>

      {showStart && (
        <StartTestDialog experiment={experiment} projectId={projectId} onClose={() => setShowStart(false)} />
      )}
      {showComplete && (
        <CompleteTestDialog experiment={experiment} projectId={projectId} onClose={() => setShowComplete(false)} />
      )}
    </div>
  );
}

export function DiagnosisPanel({ state }: { state: ProjectState }) {
  const projectId = state.project.id;
  const diagnosis = state.latest_diagnosis;
  const experiment = state.active_experiment;
  const requestDiagnosis = useRequestDiagnosis(projectId);
  const pushToast = useUiStore((s) => s.pushToast);

  const runDiagnosis = async () => {
    try {
      await requestDiagnosis.mutateAsync();
      pushToast("success", "Diagnosis complete. Review the ranked hypotheses.");
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  const testIsActive = experiment && (experiment.status === "running" || experiment.status === "result_required");

  return (
    <section className="panel panel-diagnosis" aria-label="Diagnosis">
      <div className="row-between">
        <h2>Diagnosis</h2>
        <button
          onClick={runDiagnosis}
          disabled={requestDiagnosis.isPending || !state.latest_symptom || Boolean(testIsActive)}
          title={
            !state.latest_symptom
              ? "Report a symptom first so there's something to diagnose."
              : testIsActive
                ? "Record the running test's result before re-diagnosing."
                : undefined
          }
        >
          {requestDiagnosis.isPending ? "Analyzing…" : diagnosis ? "Re-run diagnosis" : "Run diagnosis"}
        </button>
      </div>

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
          </div>

          <div className="panel-section">
            <h3>Hypotheses</h3>
            {diagnosis.hypotheses.map((h) => (
              <HypothesisCard key={h.id} hypothesis={h} />
            ))}
          </div>

          {experiment && experiment.status !== "completed" && experiment.status !== "cancelled" && (
            <NextTestCard experiment={experiment} projectId={projectId} />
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
    </section>
  );
}
