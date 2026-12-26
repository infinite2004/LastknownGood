import { useState } from "react";
import { useTimeline } from "../../api/hooks";
import { EmptyState } from "../common";
import { formatTime } from "../format";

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
  const { data: events } = useTimeline(projectId);
  const [filter, setFilter] = useState("all");
  const visible = events?.filter((event) => filter === "all" ||
    (filter === "tests" ? /test|result|hypothesis/.test(event.event_type) :
      filter === "setup" ? /project|pin|component|firmware|git/.test(event.event_type) :
        /symptom|observation|evidence/.test(event.event_type)));

  return (
    <section className="panel panel-timeline" aria-label="Timeline" tabIndex={0}>
      <h2>Timeline</h2>
      <label className="field">Activity filter<select value={filter} onChange={(event) => setFilter(event.target.value)}><option value="all">All activity</option><option value="tests">Tests and results</option><option value="setup">Configuration and firmware</option><option value="evidence">Symptoms and evidence</option></select></label>
      {!events || events.length === 0 ? (
        <EmptyState title="Nothing recorded yet." hint="Every action lands here, append-only." />
      ) : (
        <div>
          {[...(visible ?? [])].reverse().map((event) => (
            <div key={event.id} className="timeline-event">
              <time dateTime={event.created_at}>{formatTime(event.created_at)}</time>
              <span className="etype">{EVENT_LABELS[event.event_type] ?? event.event_type}</span>
              <p className="small">{event.title}</p>
              {event.description && <p className="small dim">{event.description}</p>}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
