import type { ProjectState } from "@shared/api";
import { useUiStore } from "../../stores/ui";
import { SerialMonitor } from "./SerialMonitor";
import { EvidenceTab } from "./EvidenceTab";
import { FirmwareTab } from "./FirmwareTab";

const TABS = [
  { id: "serial", label: "Serial monitor" },
  { id: "evidence", label: "Evidence" },
  { id: "firmware", label: "Firmware" },
] as const;

export function BottomDock({ state }: { state: ProjectState }) {
  const tab = useUiStore((s) => s.bottomTab);
  const setTab = useUiStore((s) => s.setBottomTab);

  return (
    <section className="panel panel-bottom" aria-label="Instruments">
      <div className="dock-tabs" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div className="dock-body" role="tabpanel">
        {tab === "serial" && <SerialMonitor state={state} />}
        {tab === "evidence" && <EvidenceTab projectId={state.project.id} provenance={state.diagnosis_provenance?.diagnosis_id === state.latest_diagnosis?.id ? state.diagnosis_provenance : null} />}
        {tab === "firmware" && <FirmwareTab state={state} />}
      </div>
    </section>
  );
}
