/** Lightweight client-only UI state (Zustand). */
import { create } from "zustand";

export interface Toast { id: number; kind: "info" | "success" | "warning" | "error"; message: string }

interface UiState {
  projectScope: number | null;
  selectedEvidenceId: number | null;
  selectEvidence: (id: number) => void;
  serialPaused: boolean;
  serialAutoScroll: boolean;
  serialFilter: string;
  bottomTab: "serial" | "evidence" | "firmware";
  toasts: Toast[];
  setProjectScope: (projectId: number | null) => void;
  resetProjectUi: () => void;
  setSerialPaused: (paused: boolean) => void;
  setSerialAutoScroll: (auto: boolean) => void;
  setSerialFilter: (filter: string) => void;
  setBottomTab: (tab: UiState["bottomTab"]) => void;
  pushToast: (kind: Toast["kind"], message: string) => void;
  dismissToast: (id: number) => void;
}

type ProjectUiState = Pick<
  UiState,
  "selectedEvidenceId" | "serialPaused" | "serialAutoScroll" | "serialFilter" | "bottomTab"
>;

const initialProjectUi: ProjectUiState = {
  selectedEvidenceId: null,
  serialPaused: false,
  serialAutoScroll: true,
  serialFilter: "",
  bottomTab: "serial",
};

let nextToastId = 1;

export const useUiStore = create<UiState>((set) => ({
  projectScope: null,
  ...initialProjectUi,
  selectEvidence: (id) => set({ selectedEvidenceId: id, bottomTab: "evidence" }),
  toasts: [],
  setProjectScope: (projectScope) =>
    set((state) => (state.projectScope === projectScope ? state : { projectScope, ...initialProjectUi })),
  resetProjectUi: () => set(initialProjectUi),
  setSerialPaused: (serialPaused) => set({ serialPaused }),
  setSerialAutoScroll: (serialAutoScroll) => set({ serialAutoScroll }),
  setSerialFilter: (serialFilter) => set({ serialFilter }),
  setBottomTab: (bottomTab) => set({ bottomTab }),
  pushToast: (kind, message) =>
    set((state) => ({ toasts: [...state.toasts, { id: nextToastId++, kind, message }].slice(-4) })),
  dismissToast: (id) => set((state) => ({ toasts: state.toasts.filter((t) => t.id !== id) })),
}));
