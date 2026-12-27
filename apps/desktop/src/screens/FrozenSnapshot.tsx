import { Link, useParams, useSearchParams } from "react-router-dom";
import { useContextVersion } from "../api/hooks";
import { FrozenSnapshotRecord } from "../components/workspace/FrozenSnapshotRecord";
import { positiveRouteId } from "../components/snapshotRoutes";

function ExactSnapshot({ projectId, conversationId, versionId, digest }: {
  projectId: number; conversationId: number; versionId: number; digest: string | null;
}) {
  const query = useContextVersion(projectId, conversationId, versionId);
  const version = query.data;
  const matches = version && version.id === versionId && version.project_id === projectId &&
    version.conversation_id === conversationId && version.snapshot?.project_id === projectId &&
    version.snapshot?.conversation_id === conversationId && Array.isArray(version.snapshot.messages) &&
    Array.isArray(version.snapshot.evidence) && /^[a-f0-9]{64}$/.test(version.digest) &&
    (digest === null || digest === version.digest);
  return (
    <main className="page assistant-page">
      <div className="page-head">
        <div><span className="page-eyebrow">HISTORICAL CONTEXT / READ ONLY</span><h1>Saved context #{versionId}</h1></div>
        <div className="row"><Link className="button" to={`/projects/${projectId}`}>Workspace</Link><Link className="button" to={`/projects/${projectId}/jobs`}>Jobs &amp; Recovery</Link></div>
      </div>
      <p className="small dim mono">Project #{projectId} · conversation #{conversationId} · context version #{versionId}</p>
      <p className="callout info">This is the exact saved local snapshot, not the redacted outbound diagnosis payload. Viewing it does not grant approval, send data, or rerun a diagnosis.</p>
      {query.isPending ? <p role="status">Loading the referenced snapshot…</p> : query.isError || !matches ? (
        <div className="callout error" role="alert">
          <p>The referenced snapshot is unavailable or does not match this project, conversation or digest. No other snapshot has been opened.</p>
          {query.isError && <button type="button" onClick={() => void query.refetch()}>Try again</button>}
        </div>
      ) : (
        <section className="assistant-panel assistant-snapshot-detail" aria-label={`Snapshot ${version.id} detail`}>
          <FrozenSnapshotRecord version={version} />
          <details className="assistant-snapshot-section"><summary>Full frozen snapshot JSON</summary><pre className="context-json assistant-snapshot-json">{JSON.stringify(version.snapshot, null, 2)}</pre></details>
        </section>
      )}
      <p><Link to={`/projects/${projectId}/assistant`}>Open project assistant separately</Link> to create or review a new context. This history page cannot submit a diagnosis.</p>
    </main>
  );
}

export function FrozenSnapshot() {
  const params = useParams();
  const [search] = useSearchParams();
  const projectId = positiveRouteId(params.projectId);
  const conversationId = positiveRouteId(params.conversationId);
  const versionId = positiveRouteId(params.versionId);
  const digests = search.getAll("digest");
  const digest = digests[0] ?? null;
  if (projectId === null || conversationId === null || versionId === null || digests.length > 1 || (digest !== null && !/^[a-f0-9]{64}$/.test(digest))) {
    return <main className="page"><div className="callout error" role="alert"><p>Invalid saved-context link. No snapshot has been opened.</p><Link to="/">Back to projects</Link></div></main>;
  }
  return <ExactSnapshot key={`${projectId}:${conversationId}:${versionId}:${digest ?? ""}`} projectId={projectId} conversationId={conversationId} versionId={versionId} digest={digest} />;
}
