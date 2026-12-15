import { Link } from "react-router-dom";
import type { ProjectState } from "@shared/api";
import { EmptyState } from "../common";

export function FirmwareTab({ state }: { state: ProjectState }) {
  const git = state.git;
  const firmwarePath = state.project.firmware_path;

  if (!firmwarePath && (!git || !git.is_repo)) {
    return (
      <EmptyState
        title="No firmware folder linked."
        hint="Set a firmware folder in project settings so changes are tracked automatically. LastKnownGood only reads — it never edits, flashes, or commits."
      />
    );
  }

  return (
    <div>
      <Link to={`/projects/${state.project.id}/settings`}>Change or relink folders</Link>
      <dl className="readout">
        <dt>Folder</dt>
        <dd className="mono">{firmwarePath ?? "—"}</dd>
        <dt>Git</dt>
        <dd>
          {git?.is_repo ? (
            <span className="mono">
              {git.branch ?? "?"} @ {git.commit_short ?? "?"}
              {git.dirty ? " · uncommitted changes" : " · clean"}
            </span>
          ) : (
            "not a git repository"
          )}
        </dd>
      </dl>

      {git?.is_repo && git.changed_files.length > 0 && (
        <div className="section-gap">
          <h3 className="small dim">Changed since last commit</h3>
          <ul>
            {git.changed_files.map((file) => (
              <li key={file} className="small mono">
                {file}
              </li>
            ))}
          </ul>
        </div>
      )}

      {git?.is_repo && git.diff_summary && (
        <div className="section-gap">
          <h3 className="small dim">Diff summary</h3>
          <pre className="diff-summary">{git.diff_summary}</pre>
        </div>
      )}

      <p className="small dim section-gap">
        Read-only view. Flashing, committing, and reverting stay in your own tools — this panel just records what
        changed and when.
      </p>
    </div>
  );
}
