import { Link } from "react-router-dom";
import type { ProjectState } from "@shared/api";
import { useEvidence } from "../../api/hooks";
import { useUiStore } from "../../stores/ui";
import { parseBuildReceipt } from "./buildReceipt";
import { parseArduinoContext, matchesArduinoSketch } from "./arduinoContext";
import { formatTime } from "../format";

const FAILURE_LABEL = {
  none: "No failure reported",
  host_toolchain_architecture: "Host compiler architecture",
  build_failed: "Build failed; cause not classified",
  source_changed: "Source changed during build; result not reproducible",
  tool_timeout: "Build timed out",
  tool_output_invalid: "Build output could not be validated",
} as const;

export function FirmwareTab({ state }: { state: ProjectState }) {
  const projectId = state.project.id;
  const git = state.git;
  const firmwarePath = state.project.firmware_path;
  const evidence = useEvidence(projectId);
  const setTab = useUiStore(s => s.setBottomTab);
  const selectEvidence = useUiStore(s => s.selectEvidence);
  const receipts = (evidence.data ?? []).flatMap(item => {
    if (item.project_id !== projectId || item.deleted_at || item.extraction_status !== "complete" || item.mime_type !== "application/json") return [];
    const receipt = parseBuildReceipt(item.extracted_text);
    return receipt ? [{ item, receipt }] : [];
  }).sort((a,b) => b.item.id - a.item.id);

  const ideContexts = (evidence.data ?? []).flatMap(item => {
    if (item.project_id !== projectId || item.deleted_at || item.extraction_status !== "complete" || item.mime_type !== "application/json") return [];
    const context = parseArduinoContext(item.extracted_text);
    return context ? [{item, context}] : [];
  }).sort((a,b)=>b.item.id-a.item.id);
  return <div className="toolchain-view">
    <div className="row-between toolchain-header">
      <div><h3>External toolchain</h3><p className="small dim">Arduino / PlatformIO own build and upload. LastKnownGood verifies evidence.</p></div>
      <div className="row">
        <button onClick={() => setTab("evidence")}>Import build receipt or source</button>
        <Link to={`/projects/${projectId}/settings`}>{firmwarePath ? "Change linked source" : "Link source folder"}</Link>
      </div>
    </div>
    <section aria-label="Arduino IDE context">
      <h3>Arduino IDE context</h3>
      {ideContexts.length===0 ? <p className="small dim">Save Bench Context from the Arduino extension, then attach the local JSON in Evidence.</p> :
        ideContexts.map(({item,context})=><article className="evidence-card" key={item.id}>
          <div className="row-between"><strong>{context.sketch}</strong><span className="kv-inline">{matchesArduinoSketch(firmwarePath,context.sketch_path)?"Linked path matches":"Check linked sketch path"}</span></div>
          <p className="small">{context.board_fqbn ?? "No selected board"} · {context.selected_port ?? "No selected port"}</p>
          <p className="small dim">{formatTime(context.captured_at)} · saved IDE context, not a live session or verified build</p>
          <p className="small">{context.compilation_summary?"IDE-reported compilation summary available; freshness unknown.":"No compilation summary was reported."}</p>
          <button onClick={()=>selectEvidence(item.id)}>Inspect IDE context #{item.id}</button>
        </article>)}
    </section>
    <p className="small dim">Reported build receipts · no flash or physical acceptance inferred. Match the displayed sketch and board yourself.</p>
    {evidence.isPending ? <p role="status">Loading build evidence…</p> : evidence.isError ? <p role="alert">Build evidence unavailable. Return to Evidence to refresh.</p> : receipts.length === 0 ? <p className="small">No validated-format build receipts attached yet.</p> : <div className="toolchain-receipts">{receipts.map(({item, receipt}) => <article key={item.id} className="evidence-card toolchain-receipt" aria-label={`Build receipt ${item.id}`}>
      <div className="row-between"><strong>{receipt.success ? "Reported build succeeded" : "Reported build failed"}</strong><span className="kv-inline">Exit {receipt.exit_code}</span></div>
      <p className="small">{receipt.sketch} · {receipt.board_fqbn}</p>
      <p className="small"><strong>{FAILURE_LABEL[receipt.error_class]}</strong></p>
      <p className="small dim">{formatTime(receipt.recorded_at)} · {receipt.tool} {receipt.tool_version} · core {receipt.platform_version ?? "unknown"}</p>
      <p className="small dim">Wrapper reports no upload invocation · physical test not performed · {item.include_in_ai_context ? "eligible for AI context review" : "excluded from AI context"}</p>
      <details><summary>Source fingerprint (reported)</summary><p className="small mono">SHA-256 ({receipt.source_scope ?? "legacy scope unknown"}): {receipt.source_sha256}</p><p className="small dim">Not an attestation of dependencies, current source or hardware.</p></details>
      <button className="small" onClick={() => selectEvidence(item.id)}>Inspect local receipt #{item.id}</button>
    </article>)}</div>}
    <details className="toolchain-details"><summary>How the Arduino handoff works</summary>
      <ol className="small">
        <li>Link the sketch source folder and select its board.</li>
        <li>Compile in the external tool. Record a build receipt and import it as local evidence.</li>
        <li>Before an intentional upload, disconnect LastKnownGood serial monitoring. Upload in the external tool, then reconnect at the firmware baud rate.</li>
        <li>Observe real output and the hardware. Only mark working after a physical result.</li>
      </ol>
      <p className="small dim">There is no build execution or hardware write action in this view.</p>
    </details>
    <details className="toolchain-details"><summary>Source folder and Git state</summary>
      <dl className="readout">
        <dt>Source folder</dt><dd className="mono">{firmwarePath ?? "Not linked"}</dd>
        <dt>Git</dt><dd>{git?.is_repo ? <span className="mono">{git.branch ?? "?"} @ {git.commit_short ?? "?"}{git.dirty ? " · uncommitted changes" : " · clean"}</span> : "Not a linked Git repository"}</dd>
      </dl>
      {git?.is_repo && git.changed_files.length > 0 && <div className="section-gap">
        <h3 className="small dim">Changed since last commit</h3>
        <ul>{git.changed_files.map(file => <li key={file} className="small mono">{file}</li>)}</ul>
        {git.diff_summary && <pre className="diff-summary">{git.diff_summary}</pre>}
      </div>}
    </details>
  </div>;
}
