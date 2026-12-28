import { useId, useRef, type KeyboardEvent } from "react";
import type { ProjectState } from "@shared/api";
import { useUiStore } from "../../stores/ui";
import { SerialMonitor } from "./SerialMonitor";
import { EvidenceTab } from "./EvidenceTab";
import { FirmwareTab } from "./FirmwareTab";

const TABS = [
  { id: "serial", label: "Serial monitor" },
  { id: "evidence", label: "Evidence" },
  { id: "firmware", label: "Toolchain" },
] as const;

export function BottomDock({ state }: { state: ProjectState }) {
  const tab = useUiStore((s) => s.bottomTab);
  const setTab = useUiStore((s) => s.setBottomTab);

  const groupId = useId();
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  function navigateTabs(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    let next: number;
    switch (event.key) {
      case "ArrowRight": next = (index + 1) % TABS.length; break;
      case "ArrowLeft": next = (index - 1 + TABS.length) % TABS.length; break;
      case "Home": next = 0; break;
      case "End": next = TABS.length - 1; break;
      default: return;
    }
    event.preventDefault();
    setTab(TABS[next].id);
    tabRefs.current[next]?.focus();
  }

  return (
    <section className="panel panel-bottom" aria-label="Instruments">
      <div className="dock-tabs" role="tablist" aria-label="Workspace instruments">
        {TABS.map((t, index) => (
          <button
            key={t.id}
            role="tab"
            id={`${groupId}-${t.id}`}
            aria-controls={`${groupId}-panel`}
            ref={(element) => { tabRefs.current[index] = element; }}
            tabIndex={tab === t.id ? 0 : -1}
            onKeyDown={(event) => navigateTabs(event, index)}
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div className="dock-body" role="tabpanel" id={`${groupId}-panel`} aria-labelledby={`${groupId}-${tab}`} tabIndex={0}>
        {tab === "serial" && <SerialMonitor key={state.project.id} state={state} />}
        {tab === "evidence" && <EvidenceTab projectId={state.project.id} provenance={state.diagnosis_provenance?.diagnosis_id === state.latest_diagnosis?.id ? state.diagnosis_provenance : null} />}
        {tab === "firmware" && <FirmwareTab key={state.project.id} state={state} />}
      </div>
    </section>
  );
}
