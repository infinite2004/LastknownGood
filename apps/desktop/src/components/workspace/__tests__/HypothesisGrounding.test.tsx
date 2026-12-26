import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it } from "vitest";
import type { DiagnosisProvenance } from "@shared/generated/models";
import { HypothesisCard } from "../DiagnosisPanel";
import { useUiStore } from "../../../stores/ui";

const hypothesis = { id: 1, rank: 1, cause: "Possible mismatch", confidence: .9, status: "unconfirmed" as const, supporting_evidence: ["Observed label"], contradicting_evidence: ["Conflicting record"], supporting_evidence_ids: [12, 14, 15], contradicting_evidence_ids: [13], uncertainties: ["Voltage unmeasured"] };
const provenance: DiagnosisProvenance = {
  diagnosis_id: 1, project_id: 1, current_revision: 3,
  citations: [
    { evidence_id: 12, reviewed: true, availability: "current", currently_included: false },
    { evidence_id: 13, reviewed: true, availability: "removed", deleted_at: "2026-01-03T00:00:00" },
    { evidence_id: 14, reviewed: false, availability: "unavailable" },
    { evidence_id: 15, reviewed: true, availability: "current", checksum_matches_review: false },
  ],
};
afterEach(() => useUiStore.getState().setProjectScope(null));

it("opens current and removed reviewed evidence by keyboard, preserving provenance and uncertainty", async () => {
  useUiStore.getState().setProjectScope(1);
  render(<HypothesisCard hypothesis={hypothesis} provenance={provenance} />);
  expect(screen.getByText(/Voltage unmeasured/)).toBeInTheDocument();
  const button = screen.getByRole("button", { name: "Supporting evidence #12" });
  button.focus();
  await userEvent.keyboard("{Enter}");
  expect(useUiStore.getState().bottomTab).toBe("evidence");
  expect(useUiStore.getState().selectedEvidenceId).toBe(12);
  expect(screen.getByText(/now excluded from new diagnoses/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Contradicting evidence #13" }));
  expect(useUiStore.getState().selectedEvidenceId).toBe(13);
  expect(screen.getByText(/Removed · historical record only/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Supporting evidence #14" })).toBeNull();
  expect(screen.getByText(/Not verified in reviewed context/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Supporting evidence #15" })).toBeNull();
  expect(screen.queryByRole("meter")).not.toBeInTheDocument();
});

it("never opens citations from a different project or without provenance", () => {
  useUiStore.getState().setProjectScope(2);
  const view = render(<HypothesisCard hypothesis={hypothesis} provenance={provenance} />);
  expect(screen.queryAllByRole("button")).toHaveLength(0);
  expect(useUiStore.getState().selectedEvidenceId).toBeNull();
  view.rerender(<HypothesisCard hypothesis={hypothesis} />);
  expect(screen.queryAllByRole("button")).toHaveLength(0);
});
