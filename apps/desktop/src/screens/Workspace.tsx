import { useLayoutEffect } from "react";
import { useParams } from "react-router-dom";
import { useProjectState } from "../api/hooks";
import { describeError } from "../components/format";
import { ProjectStatePanel } from "../components/workspace/ProjectStatePanel";
import { DiagnosisPanel } from "../components/workspace/DiagnosisPanel";
import { TimelinePanel } from "../components/workspace/TimelinePanel";
import { BottomDock } from "../components/workspace/BottomDock";
import { useUiStore } from "../stores/ui";

function ProjectWorkspace({ projectId }: { projectId: number }) {
  const { data: state, error, isLoading } = useProjectState(projectId);
  const setProjectScope = useUiStore((s) => s.setProjectScope);
  const resetProjectUi = useUiStore((s) => s.resetProjectUi);

  // Remounting this component by projectId clears component-local dialogs/forms,
  // and resetting the store clears project-scoped selection and dock controls.
  useLayoutEffect(() => {
    setProjectScope(projectId);
    resetProjectUi();
  }, [projectId, resetProjectUi, setProjectScope]);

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
    <div className="workspace" aria-label={`Workspace for ${state.project.name}`}>
      <ProjectStatePanel state={state} />
      <DiagnosisPanel state={state} />
      <TimelinePanel projectId={projectId} />
      <BottomDock state={state} />
    </div>
  );
}

export function Workspace() {
  const params = useParams();
  const projectId = Number(params.projectId);

  if (!Number.isFinite(projectId)) {
    return (
      <main className="page">
        <div className="callout error">That project link isn't valid. Head back to Projects and pick one.</div>
      </main>
    );
  }

  return <ProjectWorkspace key={projectId} projectId={projectId} />;
}
