import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { HypothesisCard } from "../DiagnosisPanel";
import { useUiStore } from "../../../stores/ui";

it("opens referenced evidence and labels explanations without probability claims", () => {
  render(<HypothesisCard hypothesis={{ id: 1, rank: 1, cause: "Possible mismatch", confidence: .9, status: "unconfirmed", supporting_evidence: ["Observed label"], contradicting_evidence: ["Conflicting record"], supporting_evidence_ids: [12], contradicting_evidence_ids: [13], uncertainties: ["Voltage unmeasured"] }} />);
  expect(screen.getByText(/Voltage unmeasured/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Supporting evidence #12" }));
  expect(useUiStore.getState().bottomTab).toBe("evidence");
  expect(useUiStore.getState().selectedEvidenceId).toBe(12);
  fireEvent.click(screen.getByRole("button", { name: "Contradicting evidence #13" }));
  expect(useUiStore.getState().selectedEvidenceId).toBe(13);
  expect(screen.queryByRole("meter")).not.toBeInTheDocument();
});
