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

  return (
    <section className="panel panel-timeline" aria-label="Timeline">
      <h2>Timeline</h2>
      {!events || events.length === 0 ? (
        <EmptyState title="Nothing recorded yet." hint="Every action lands here, append-only." />
      ) : (
        <div>
          {[...events].reverse().map((event) => (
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
