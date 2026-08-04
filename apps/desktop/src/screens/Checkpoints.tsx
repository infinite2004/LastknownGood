import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import type { Checkpoint } from "@shared/api";
import { API } from "../api/client";
import { useCheckpoints, useCompareCheckpoints, useExportReport } from "../api/hooks";
import { EmptyState, describeError, formatTime } from "../components/common";
import { useUiStore } from "../stores/ui";

/* Diff payload shapes from app.domain.comparison.compare_snapshots */
type Scalar = { from: unknown; to: unknown } | null;
interface KeyedDiff {
  added: string[];
  removed: string[];
  changed: Array<Record<string, unknown> & { changes: Record<string, { from: unknown; to: unknown }> }>;
}
interface MappingDiff { added: string[]; removed: string[]; changed: string[] }
interface Differences {
  identical?: boolean;
  pins?: KeyedDiff;
  components?: KeyedDiff;
  firmware?: MappingDiff;
  dependencies?: MappingDiff;
  evidence?: MappingDiff;
  power?: Scalar;
  board?: Scalar;
  serial?: { port: Scalar; baud_rate: Scalar };
  git?: { commit: Scalar; branch: Scalar; dirty: Scalar };
}

function FromTo({ change }: { change: { from: unknown; to: unknown } }) {
  return (
    <>
      <span className="diff-from">{String(change.from ?? "—")}</span>
      {" → "}
      <span className="diff-to">{String(change.to ?? "—")}</span>
    </>
  );
}

function KeyedDiffBlock({ title, diff, keyName }: { title: string; diff?: KeyedDiff; keyName: string }) {
  if (!diff || (diff.added.length === 0 && diff.removed.length === 0 && diff.changed.length === 0)) return null;
  return (
    <div className="diff-block">
      <h4>{title}</h4>
      {diff.added.map((name) => (
        <p key={`a-${name}`} className="diff-change">
          {name}: <span className="diff-to">added</span>
        </p>
      ))}
      {diff.removed.map((name) => (
        <p key={`r-${name}`} className="diff-change">
          {name}: <span className="diff-from">removed</span>
        </p>
      ))}
      {diff.changed.map((item, i) => (
        <div key={`c-${i}`}>
          {Object.entries(item.changes).map(([field, change]) => (
            <p key={field} className="diff-change">
              {String(item[keyName])} {field}: <FromTo change={change} />
            </p>
          ))}
        </div>
      ))}
    </div>
  );
}

function MappingDiffBlock({ title, diff }: { title: string; diff?: MappingDiff }) {
  if (!diff || (diff.added.length === 0 && diff.removed.length === 0 && diff.changed.length === 0)) return null;
  return (
    <div className="diff-block">
      <h4>{title}</h4>
      {diff.added.map((name) => (
        <p key={`a-${name}`} className="diff-change">
          {name}: <span className="diff-to">added</span>
        </p>
      ))}
      {diff.removed.map((name) => (
        <p key={`r-${name}`} className="diff-change">
          {name}: <span className="diff-from">removed</span>
        </p>
      ))}
      {diff.changed.map((name) => (
        <p key={`c-${name}`} className="diff-change">
          {name}: <span className="diff-to">changed</span>
        </p>
      ))}
    </div>
  );
}

function ScalarDiffBlock({ title, entries }: { title: string; entries: Array<[string, Scalar | undefined]> }) {
  const active = entries.filter((entry): entry is [string, { from: unknown; to: unknown }] => Boolean(entry[1]));
  if (active.length === 0) return null;
  return (
    <div className="diff-block">
      <h4>{title}</h4>
      {active.map(([label, change]) => (
        <p key={label} className="diff-change">
          {label}: <FromTo change={change} />
        </p>
      ))}
    </div>
  );
}

export function Checkpoints() {
  const params = useParams();
  const projectId = Number(params.projectId);
  const { data: checkpoints } = useCheckpoints(projectId);
  const compare = useCompareCheckpoints();
  const exportReport = useExportReport(projectId);
  const pushToast = useUiStore((s) => s.pushToast);

  const [selected, setSelected] = useState<number[]>([]);

  const toggle = (id: number) => {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id].slice(-2)));
  };

  const runCompare = async () => {
    if (selected.length !== 2) return;
    const [a, b] = [...selected].sort((x, y) => x - y);
    try {
      await compare.mutateAsync({ left_checkpoint_id: a, right_checkpoint_id: b });
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  const doExport = async () => {
    try {
      const reports = await exportReport.mutateAsync("both");
      pushToast("success", `Report exported (${reports.length} file(s)). Download from the links below.`);
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  const differences = compare.data?.differences as Differences | undefined;

  return (
    <main className="page">
      <div className="page-head">
        <h1>Checkpoints</h1>
        <div className="row">
          <button onClick={doExport} disabled={exportReport.isPending}>
            {exportReport.isPending ? "Exporting…" : "Export report"}
          </button>
          <Link to={`/projects/${projectId}`} className="button">
            Back to workspace
          </Link>
        </div>
      </div>

      {exportReport.data && (
        <div className="callout info">
          Report saved.{" "}
          {exportReport.data.map((report) => (
            <a
              key={report.id}
              href={`${API}/reports/${report.id}/download`}
              target="_blank"
              rel="noreferrer"
              style={{ marginRight: 10 }}
            >
              Download {report.format}
            </a>
          ))}
        </div>
      )}

      {!checkpoints || checkpoints.length === 0 ? (
        <EmptyState
          title="No checkpoints yet."
          hint="When the project works, mark it as working and save a checkpoint. That snapshot becomes your safety net."
        />
      ) : (
        <>
          <p className="small dim">Select two checkpoints to see exactly what changed between them.</p>
          <div className="card-list">
            {checkpoints.map((checkpoint: Checkpoint) => (
              <div key={checkpoint.id} className="project-card">
                <div className="project-card-head">
                  <label className="check">
                    <input
                      type="checkbox"
                      checked={selected.includes(checkpoint.id)}
                      onChange={() => toggle(checkpoint.id)}
                      aria-label={`Select ${checkpoint.name} for comparison`}
                    />
                    <strong>{checkpoint.name}</strong>
                  </label>
                  <span className="badge working">known good</span>
                </div>
                {checkpoint.description && <p className="small dim">{checkpoint.description}</p>}
                <p className="small mono dim">
                  {formatTime(checkpoint.created_at)}
                  {checkpoint.git_commit ? ` · ${checkpoint.git_commit.slice(0, 8)}` : ""}
                  {checkpoint.firmware_hash ? ` · fw ${checkpoint.firmware_hash.slice(0, 8)}` : ""}
                </p>
                <a href={`${API}/checkpoints/${checkpoint.id}/download`} target="_blank" rel="noreferrer" className="small">
                  Download firmware archive
                </a>
              </div>
            ))}
          </div>

          <div className="row section-gap">
            <button className="primary" onClick={runCompare} disabled={selected.length !== 2 || compare.isPending}>
              {compare.isPending ? "Comparing…" : "Compare selected"}
            </button>
            {selected.length !== 2 && <span className="small dim">Pick exactly two.</span>}
          </div>

          {differences && (
            <div className="diff-grid section-gap">
              {differences.identical ? (
                <div className="callout info">These two checkpoints are identical — nothing changed between them.</div>
              ) : (
                <>
                  <KeyedDiffBlock title="Pins" diff={differences.pins} keyName="signal_name" />
                  <KeyedDiffBlock title="Components" diff={differences.components} keyName="model" />
                  <MappingDiffBlock title="Firmware files" diff={differences.firmware} />
                  <MappingDiffBlock title="Dependencies" diff={differences.dependencies} />
                  <ScalarDiffBlock
                    title="Setup"
                    entries={[
                      ["power", differences.power],
                      ["board", differences.board],
                      ["serial port", differences.serial?.port],
                      ["baud rate", differences.serial?.baud_rate],
                    ]}
                  />
                  <ScalarDiffBlock
                    title="Git"
                    entries={[
                      ["commit", differences.git?.commit],
                      ["branch", differences.git?.branch],
                      ["dirty", differences.git?.dirty],
                    ]}
                  />
                  <MappingDiffBlock title="Evidence" diff={differences.evidence} />
                </>
              )}
            </div>
          )}
        </>
      )}
    </main>
  );
}
