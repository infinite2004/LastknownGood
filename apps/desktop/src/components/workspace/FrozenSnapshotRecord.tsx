import type { ContextVersion } from "@shared/api";
import { formatTime } from "../format";

/** Display only the immutable local record, without creating approval or transmitting data. */
export function FrozenSnapshotRecord({ version }: { version: ContextVersion }) {
  const snapshot = version.snapshot;
  return (
    <>
      <header className="assistant-panel-head">
        <span className="page-eyebrow">Frozen local snapshot</span>
        <h4>Snapshot #{version.id}</h4>
        <p className="small dim">
          Saved {formatTime(version.created_at)} · immutable · local-only, not provider consent
        </p>
      </header>

      <p className="callout info">
        Local-only frozen context. Saving or viewing this snapshot did not call a model or cloud provider and is not consent to send data to one.
      </p>

      <dl className="readout assistant-readout">
        <dt>Schema version</dt>
        <dd>{snapshot.schema_version}</dd>
        <dt>Project</dt>
        <dd>#{snapshot.project_id}</dd>
        <dt>Conversation</dt>
        <dd>#{snapshot.conversation_id}</dd>
        <dt>Digest (SHA-256)</dt>
        <dd>
          <code className="assistant-digest">{version.digest}</code>
        </dd>
      </dl>

      <div className="assistant-snapshot-section">
        <h5>Frozen messages ({snapshot.messages.length})</h5>
        {snapshot.messages.length === 0 ? (
          <p className="small dim">No messages in this snapshot.</p>
        ) : (
          <ol className="assistant-snapshot-list">
            {snapshot.messages.map((message) => (
              <li key={message.id} className="assistant-snapshot-message">
                <div className="row">
                  <span className="badge setup">#{message.id}</span>
                  <span className="badge">{message.kind}</span>
                  <span className="small dim">author: {message.author_type === "user" ? "user (local)" : message.author_type}</span>
                </div>
                <p className="assistant-message-content">{message.content}</p>
              </li>
            ))}
          </ol>
        )}
      </div>

      <div className="assistant-snapshot-section">
        <h5>Frozen evidence references ({snapshot.evidence.length})</h5>
        {snapshot.evidence.length === 0 ? (
          <p className="small dim">No evidence references in this snapshot.</p>
        ) : (
          <ul className="assistant-snapshot-list">
            {snapshot.evidence.map((evidence) => (
              <li key={evidence.id} className="assistant-snapshot-evidence">
                <span className="mono">Evidence #{evidence.id}</span>
                <span className="small dim mono assistant-break">
                  checksum: {evidence.checksum ?? "not recorded"}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>

    </>
  );
}
