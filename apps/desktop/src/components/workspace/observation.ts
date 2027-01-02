import type { Experiment } from "@shared/api";

export function canReviewObservation(experiment: Experiment, projectId: number): boolean {
  return experiment.project_id === projectId && experiment.status === "proposed" &&
    experiment.risk_level !== "blocked" && experiment.action?.version === 1 && experiment.action.kind !== "clarify";
}
