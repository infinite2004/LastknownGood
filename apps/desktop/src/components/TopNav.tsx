import { Link, NavLink, useMatch } from "react-router-dom";
import { useProjectState } from "../api/hooks";

const WORKFLOW_LABELS: Record<string, string> = {
  no_project: "No project",
  project_ready: "Ready",
  observing: "Observing",
  diagnosing: "Diagnosing",
  test_proposed: "Test proposed",
  test_running: "Test running",
  result_required: "Result required",
  working: "Working",
  checkpoint_saved: "Checkpoint saved",
};

function StatusStrip({ projectId }: { projectId: number }) {
  const { data: state } = useProjectState(projectId);
  if (!state) return null;
  const workflow = state.project.workflow_state;
  return (
    <div className="status-strip" aria-live="polite">
      <span className={`led ${state.serial_connected ? "on" : ""}`}>
        <span className="lamp" aria-hidden="true" />
        {state.serial_connected ? "Serial connected" : "Serial idle"}
      </span>
      <span className="mode-readout" title="Workflow state">
        {WORKFLOW_LABELS[workflow] ?? workflow}
      </span>
    </div>
  );
}

export function TopNav() {
  const match = useMatch("/projects/:projectId/*");
  const idMatch = useMatch("/projects/:projectId");
  const rawId = match?.params.projectId ?? idMatch?.params.projectId;
  const projectId = rawId && rawId !== "new" ? Number(rawId) : null;

  return (
    <header className="topnav">
      <Link to="/" className="wordmark">
        LastKnown<em>Good</em>
      </Link>
      {projectId !== null && Number.isFinite(projectId) && <StatusStrip projectId={projectId} />}
      <div className="spacer" />
      <nav>
        <NavLink to="/">Projects</NavLink>
        {projectId !== null && Number.isFinite(projectId) && (
          <>
            <NavLink to={`/projects/${projectId}`} end>
              Workspace
            </NavLink>
            <NavLink to={`/projects/${projectId}/checkpoints`}>Checkpoints</NavLink>
          </>
        )}
        <NavLink to="/capture-inbox">Capture Inbox</NavLink>
        {window.__TAURI__ && <button type="button" onClick={() => { void window.__TAURI__?.core.invoke("quit_application"); }}>Quit</button>}
        <NavLink to="/settings">Settings</NavLink>
        <NavLink to="/help">Help</NavLink>
      </nav>
    </header>
  );
}
