import { useState } from "react";
import { useTimeline } from "../../api/hooks";
import { EmptyState } from "../common";
import { formatTime } from "../format";
import { useUiStore } from "../../stores/ui";

const EVENT_LABELS: Record<string, string> = {
  project_created: "project",
  symptom_reported: "symptom",
  observation_added: "note",
  evidence_added: "evidence",
  serial_connected: "serial",
  serial_disconnected: "serial",
  diagnosis_completed: "diagnosis",
  experiment_started: "test",
  experiment_completed: "test",
  experiment_cancelled: "test",
  checkpoint_created: "checkpoint",
  report_exported: "report",
  firmware_changed: "firmware",
  git_commit_changed: "git",
  pin_changed: "pins",
  component_changed: "parts",
  recent_change_noted: "change",
  firmware_folder_selected: "firmware",
  status_changed: "status",
};

export function TimelinePanel({ projectId }: { projectId: number }) {
  const { data: events, isPending, isError } = useTimeline(projectId);
  const selectEvidence = useUiStore((s) => s.selectEvidence);
  const [filter, setFilter] = useState("all");
  const visible = events?.filter((event) => event.project_id === projectId && (filter === "all" ||
    (filter === "tests" ? /test|experiment|result|hypothesis/.test(event.event_type) :
      filter === "setup" ? /project|pin|component|firmware|git/.test(event.event_type) :
        /symptom|observation|evidence/.test(event.event_type))));

  return (
    <section className="panel panel-timeline" aria-label="Timeline" tabIndex={0}>
      <h2>Timeline</h2>
      <p className="small dim">Newest first</p>
      <label className="field">Activity filter<select value={filter} onChange={(event) => setFilter(event.target.value)}><option value="all">All activity</option><option value="tests">Tests and results</option><option value="setup">Configuration and firmware</option><option value="evidence">Symptoms and evidence</option></select></label>
      {isPending ? <p role="status">Loading activity…</p> : isError ? <p role="alert">Timeline unavailable. Refresh the workspace.</p> : !events || events.length === 0 ? (
        <EmptyState title="Nothing recorded yet." hint="Every action lands here, append-only." />
      ) : !visible?.length ? <EmptyState title="No matching activity." hint="Change the filter to see other events." /> : (
        <div>
          {visible.map((event) => (
            <div key={event.id} className="timeline-event">
              <time dateTime={event.created_at}>{formatTime(event.created_at)}</time>
              <span className="etype">{EVENT_LABELS[event.event_type] ?? event.event_type}</span>
              <p className="small">{event.title}</p>
              {event.description && <p className="small dim">{event.description}</p>}
              {event.related_entity_type === "evidence" && Number.isSafeInteger(event.related_entity_id) && event.related_entity_id !== null && event.related_entity_id > 0 && <button className="small" onClick={() => { if (useUiStore.getState().projectScope === projectId) selectEvidence(event.related_entity_id as number); }}>View evidence #{event.related_entity_id}</button>}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
