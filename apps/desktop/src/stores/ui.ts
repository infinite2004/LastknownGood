/** Lightweight client-only UI state (Zustand). */
import { create } from "zustand";

export interface Toast { id: number; kind: "info" | "success" | "warning" | "error"; message: string }

interface UiState {
  selectedEvidenceId: number | null;
  selectEvidence: (id: number) => void;
  serialPaused: boolean;
  serialAutoScroll: boolean;
  serialFilter: string;
  bottomTab: "serial" | "evidence" | "firmware";
  toasts: Toast[];
  setSerialPaused: (paused: boolean) => void;
  setSerialAutoScroll: (auto: boolean) => void;
  setSerialFilter: (filter: string) => void;
  setBottomTab: (tab: UiState["bottomTab"]) => void;
  pushToast: (kind: Toast["kind"], message: string) => void;
  dismissToast: (id: number) => void;
}

let nextToastId = 1;

export const useUiStore = create<UiState>((set) => ({
  selectedEvidenceId: null,
  selectEvidence: (id) => set({ selectedEvidenceId: id, bottomTab: "evidence" }),
  serialPaused: false,
  serialAutoScroll: true,
  serialFilter: "",
  bottomTab: "serial",
  toasts: [],
  setSerialPaused: (serialPaused) => set({ serialPaused }),
  setSerialAutoScroll: (serialAutoScroll) => set({ serialAutoScroll }),
  setSerialFilter: (serialFilter) => set({ serialFilter }),
  setBottomTab: (bottomTab) => set({ bottomTab }),
  pushToast: (kind, message) =>
    set((state) => ({ toasts: [...state.toasts, { id: nextToastId++, kind, message }].slice(-4) })),
  dismissToast: (id) => set((state) => ({ toasts: state.toasts.filter((t) => t.id !== id) })),
}));
