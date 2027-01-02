import { Link } from "react-router-dom";
import { useProjects } from "../api/hooks";
import { EmptyState, StatusBadge } from "../components/common";
import { describeError, formatTime } from "../components/format";

export function ProjectList() {
  const { data: projects, isLoading, error } = useProjects();

  return (
    <main className="page">
      <div className="page-head">
        <div>
          <span className="page-eyebrow">Local workspace</span>
          <h1>Projects</h1>
        </div>
        <Link to="/projects/new" className="button primary">
          New project
        </Link>
      </div>

      <div className="callout info">
        <strong>Start with one problem.</strong> Projects, evidence, and checkpoints stay on this Mac. The bundled Frozen E-Ink
        sample is simulated; Offline Demo diagnosis runs a labeled local mock, and Cloud Mode sends only the exact context
        you review and approve. Record hardware in Project settings, describe expected versus observed behavior, collect
        evidence, and run one reversible test. <Link to="/help">Read the debugging guide</Link>.
      </div>
      {error && (
        <div className="callout error" role="alert">
          {describeError(error)}
        </div>
      )}

      {isLoading && <p className="dim">Loading projects…</p>}

      {projects && projects.length === 0 && (
        <EmptyState
          title="No projects yet."
          hint="Create a project to start collecting evidence and tracking what actually works."
        />
      )}

      <div className="card-list">
        {projects?.map((project) => (
          <Link key={project.id} to={`/projects/${project.id}`} className="project-card">
            <div className="project-card-head">
              <strong>{project.name}</strong>
              <StatusBadge status={project.status} />
            </div>
            <p className="small dim">{project.description || "No description"}</p>
            <p className="small mono dim">
              {project.board_profile?.name ?? "No board selected"} · updated {formatTime(project.updated_at)}
            </p>
          </Link>
        ))}
      </div>
    </main>
  );
}
