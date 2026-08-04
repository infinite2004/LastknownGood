import { useParams } from "react-router-dom";
import { useProjectState } from "../api/hooks";
import { describeError } from "../components/common";
import { ProjectStatePanel } from "../components/workspace/ProjectStatePanel";
import { DiagnosisPanel } from "../components/workspace/DiagnosisPanel";
import { TimelinePanel } from "../components/workspace/TimelinePanel";
import { BottomDock } from "../components/workspace/BottomDock";

export function Workspace() {
  const params = useParams();
  const projectId = Number(params.projectId);
  const { data: state, error, isLoading } = useProjectState(projectId);

  if (!Number.isFinite(projectId)) {
    return (
      <main className="page">
        <div className="callout error">That project link isn't valid. Head back to Projects and pick one.</div>
      </main>
    );
  }

  if (error) {
    return (
      <main className="page">
        <div className="callout error" role="alert">
          {describeError(error)}
        </div>
      </main>
    );
  }

  if (isLoading || !state) {
    return (
      <main className="page">
        <p className="dim">Loading workspace…</p>
      </main>
    );
  }

  return (
    <div className="workspace">
      <ProjectStatePanel state={state} />
      <DiagnosisPanel state={state} />
      <TimelinePanel projectId={projectId} />
      <BottomDock state={state} />
    </div>
  );
}
