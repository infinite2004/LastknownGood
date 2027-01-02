import { useEffect } from "react";
import { Link, NavLink, useMatch } from "react-router-dom";
import { useProjectState } from "../api/hooks";
import { useUiStore } from "../stores/ui";
import { StatusBadge } from "./common";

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

function ProjectContext({ projectId }: { projectId: number }) {
  const { data: state } = useProjectState(projectId);
  if (!state) return null;
  const project = state.project;
  const workflow = project.workflow_state;
  return (
    <section className="nav-project" aria-label="Current project">
      <span className="nav-eyebrow">Current project</span>
      <strong className="nav-project-name">{project.name}</strong>
      <div className="status-strip" aria-live="polite">
        <StatusBadge status={project.status} />
        <span className="mode-readout" title="Workflow state">
          {WORKFLOW_LABELS[workflow] ?? workflow}
        </span>
        <span className={`led ${state.serial_connected ? "on" : ""}`}>
          <span className="lamp" aria-hidden="true" />
          {state.serial_connected ? "Serial connected" : "Serial idle"}
        </span>
      </div>
    </section>
  );
}

export function TopNav() {
  const match = useMatch("/projects/:projectId/*");
  const idMatch = useMatch("/projects/:projectId");
  const rawId = match?.params.projectId ?? idMatch?.params.projectId;
  const projectId = rawId && rawId !== "new" ? Number(rawId) : null;
  const validProjectId = projectId !== null && Number.isFinite(projectId) ? projectId : null;
  const setProjectScope = useUiStore((s) => s.setProjectScope);

  useEffect(() => {
    setProjectScope(validProjectId);
  }, [setProjectScope, validProjectId]);

  return (
    <header className="topnav">
      <Link to="/" className="wordmark" aria-label="LastKnownGood">
        LastKnown<em>Good</em>
      </Link>
      {validProjectId !== null && <ProjectContext projectId={validProjectId} />}
      <nav aria-label="Primary">
        <NavLink to="/" end>
          Projects
        </NavLink>
        {validProjectId !== null && (
          <>
            <NavLink to={`/projects/${validProjectId}`} end>
              Workspace
            </NavLink>
            <NavLink to={`/projects/${validProjectId}/bench`}>Bench companion</NavLink>
            <NavLink to={`/projects/${validProjectId}/checkpoints`}>Checkpoints</NavLink>
            <NavLink to={`/projects/${validProjectId}/jobs`}>Jobs &amp; Recovery</NavLink>
            <NavLink to={`/projects/${validProjectId}/assistant`}>Engineering Assistant</NavLink>
            <NavLink to={`/projects/${validProjectId}/settings`}>Project settings</NavLink>
          </>
        )}
        <NavLink to="/capture-inbox">Capture Inbox</NavLink>
        <NavLink to="/settings">Settings</NavLink>
        <NavLink to="/recovery">System recovery</NavLink>
        <NavLink to="/help">Help</NavLink>
      </nav>
      <div className="nav-spacer" />
      <p className="nav-note">Project data is stored on this Mac. Cloud diagnosis requires explicit approval. Simulated modes and hardware are labeled.</p>
      {window.__TAURI__ && (
        <button
          type="button"
          className="nav-quit"
          onClick={() => {
            void window.__TAURI__?.core.invoke("quit_application");
          }}
        >
          Quit
        </button>
      )}
    </header>
  );
}
