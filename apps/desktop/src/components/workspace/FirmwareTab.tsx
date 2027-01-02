import { useState } from "react";
import { Link } from "react-router-dom";
import type { ProjectState } from "@shared/api";
import { useEvidence, useArduinoInbox, useImportArduinoError, useArchiveArduinoError, useCheckArduinoSource } from "../../api/hooks";
import { useUiStore } from "../../stores/ui";
import { ArduinoBenchmarkPanel } from "./ArduinoBenchmarkPanel";
import { parseBuildReceipt } from "./buildReceipt";
import { parseArduinoContext, parseArduinoDiagnostic, matchesArduinoSketch } from "./arduinoContext";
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
  const importArduino = useImportArduinoError(projectId);
  const [showInbox, setShowInbox] = useState(false);
  const archiveArduino = useArchiveArduinoError(projectId);
  const sourceScan=useCheckArduinoSource(projectId);
  const [archiveReview,setArchiveReview] = useState<string|null>(null);
  const inbox = useArduinoInbox(projectId,firmwarePath,showInbox);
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
  const diagnostics = (evidence.data ?? []).flatMap(item => {
    if (item.project_id !== projectId || item.deleted_at || item.extraction_status !== "complete" || item.mime_type !== "application/json") return [];
    const diagnostic = parseArduinoDiagnostic(item.extracted_text);
    return diagnostic ? [{item,diagnostic}] : [];
  }).sort((a,b)=>b.item.id-a.item.id);
  const checked=sourceScan.data?.project_id===projectId && matchesArduinoSketch(firmwarePath,sourceScan.data.sketch_path)?sourceScan.data:null;
  const savedBoard = [
    ...diagnostics.map(({diagnostic})=>({path:diagnostic.sketch_path,board:diagnostic.board_fqbn,at:diagnostic.captured_at})),
    ...ideContexts.map(({context})=>({path:context.sketch_path,board:context.board_fqbn,at:context.captured_at})),
  ].filter(record=>record.board&&matchesArduinoSketch(firmwarePath,record.path)).sort((a,b)=>Date.parse(b.at)-Date.parse(a.at))[0];
  const labels = {host_architecture:"Host compiler architecture", source_or_library:"Source or library diagnostic",
    port_transport:"Serial or transport diagnostic", unknown:"Unclassified output"};
  return <div className="toolchain-view">
    <div className="row-between toolchain-header">
      <div><h3>External toolchain</h3><p className="small dim">Arduino / PlatformIO own build and upload. LastKnownGood verifies evidence.</p></div>
      <div className="row">
        <button onClick={() => setTab("evidence")}>Import build receipt or source</button>
        <Link to={`/projects/${projectId}/settings`}>{firmwarePath ? "Change linked source" : "Link source folder"}</Link>
      </div>
    </div>
    <section aria-label="Arduino copied output">
      <div className="row-between"><h3>Arduino diagnostics</h3>
        <button disabled={!firmwarePath || importArduino.isPending} onClick={()=>importArduino.mutate(undefined)}>
          {importArduino.isPending?"Importing…":"Import latest Arduino error"}
        </button>
      </div>
      <p className="small dim">In Arduino, copy error messages, double-click Review & save copied error (or use Diagnose copied Arduino output), then confirm the reviewed local save. Import the latest reviewed output or select an older receipt for this exact linked sketch. No automatic AI sharing.</p>
      {importArduino.isError && <p role="alert" className="small callout error">{importArduino.error.message}</p>}
      {importArduino.isSuccess && importArduino.data.project_id===projectId && <p role="status" className="small">Evidence #{importArduino.data.id} saved locally. No duplicate added on reimport.</p>}
      <div className="row section-gap">
        <button aria-expanded={showInbox} disabled={!firmwarePath} onClick={()=>setShowInbox(v=>!v)}>{showInbox?"Hide Arduino inbox":"Review Arduino inbox"}</button>
        {showInbox && <button disabled={inbox.isFetching} onClick={()=>{void inbox.refetch();}}>Refresh inbox</button>}
      </div>
      {showInbox && <section className="section-gap" aria-label="Reviewed Arduino inbox">
        <p className="small dim">Only this linked sketch. A receipt describes copied output, not a verified latest build. Choose which reviewed record to attach.</p>
        {archiveArduino.isError && <p role="alert" className="small callout error">{archiveArduino.error.message}</p>}
        {archiveArduino.isSuccess && <p role="status" className="small">Staged copy archived privately; attached evidence remains in this project.</p>}

        {inbox.isPending ? <p role="status" className="small">Loading reviewed receipts…</p> :
          inbox.isError ? <p role="alert" className="small callout error">{inbox.error.message}</p> :
          inbox.data.length===0 ? <p className="small dim">No reviewed receipts saved for this sketch.</p> :
          inbox.data.map(receipt=><article className="evidence-card" key={receipt.digest} aria-label={`Inbox receipt ${receipt.digest.slice(0,8)}`}>
            <div className="row-between"><strong>{labels[receipt.error_class]}</strong><span>{receipt.status==="pending"?"Ready to attach":receipt.status==="attached"?"Attached":"Removed from evidence"}</span></div>
            <p className="small">{receipt.board_fqbn} · {formatTime(receipt.captured_at)}</p>
            <p className="small dim">Receipt {receipt.digest.slice(0,12)}</p>
            {receipt.status==="pending" ?
              <button disabled={importArduino.isPending} onClick={()=>importArduino.mutate(receipt.digest)}>Attach reviewed receipt {receipt.digest.slice(0,8)}</button> :
              receipt.status==="attached" && typeof receipt.evidence_id==="number" ?
                <div>
                  <div className="row">
                    <button onClick={()=>{if(typeof receipt.evidence_id==="number")selectEvidence(receipt.evidence_id);}}>Inspect attached evidence #{receipt.evidence_id}</button>
                    <button disabled={archiveArduino.isPending} onClick={()=>setArchiveReview(receipt.digest)}>Archive staged copy</button>
                  </div>
                  {archiveReview===receipt.digest && <div className="section-gap">
                    <p className="small">Free one inbox slot. The identical attached evidence is verified first; the staged duplicate moves to a private recovery archive. No evidence is deleted.</p>
                    <div className="row"><button onClick={()=>setArchiveReview(null)}>Keep in inbox</button>
                    <button disabled={archiveArduino.isPending} onClick={()=>archiveArduino.mutate(receipt.digest,{onSuccess:()=>setArchiveReview(null)})}>Confirm archive</button></div>
                  </div>}
                </div> :
                <p className="small dim">Not restored automatically.</p>}
          </article>)}
      </section>}
      {diagnostics.map(({item,diagnostic})=><article className="evidence-card" key={item.id} aria-label={`Arduino diagnostic ${item.id}`}>
        <div className="row-between"><strong>{labels[diagnostic.error_class]}</strong><span>{matchesArduinoSketch(firmwarePath,diagnostic.sketch_path)?"Linked path matches":"Check linked sketch path"}</span></div>
        <p className="small">{diagnostic.board_fqbn} · {formatTime(diagnostic.captured_at)}</p>
        <p className="small dim">Operator-reviewed copied output, not proof of the latest build or hardware state. {item.include_in_ai_context?"AI eligibility enabled":"Excluded from AI context."}</p>
        {diagnostic.error_class === "host_architecture" && <p className="small callout info">The compiler executable could not run on this host. On Apple silicon an Intel-only AVR compiler may require Apple Rosetta or a supported native toolchain. Verify the compiler architecture and host support before retrying Verify. This error does not establish a wiring or board fault.</p>}
        <details><summary>Copied output</summary><pre className="diff-summary">{diagnostic.output}</pre></details>
        <button onClick={()=>selectEvidence(item.id)}>Inspect local diagnostic #{item.id}</button>
      </article>)}
    </section>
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
    <section aria-label="Arduino saved source check">
      <div className="row-between"><h3>Saved sketch fingerprint</h3><button disabled={!firmwarePath||sourceScan.isPending} onClick={()=>sourceScan.mutate()}>{sourceScan.isPending?"Checking…":"Check saved sketch"}</button></div>
      <p className="small dim">Read only the linked source-only sketch on disk, without building or uploading. Unsaved IDE edits, libraries and hardware are not verified.</p>
      {savedBoard && <p className="small">Last saved Arduino board: {savedBoard.board} · {formatTime(savedBoard.at)} (historical context)</p>}
      {sourceScan.isError && <p role="alert" className="small callout error">{sourceScan.error.message}</p>}
      {checked && <article className="evidence-card"><p className="small"><strong>{checked.files.length} saved files checked</strong> · {formatTime(checked.captured_at)}</p>
        <p className="small mono">SHA-256: {checked.source_sha256}</p>
        <details><summary>Saved file fingerprints</summary>{checked.files.map(f=><p className="small mono" key={f.relative_path}>{f.relative_path} · {f.sha256.slice(0,12)}</p>)}</details>
        <p className="small dim">{checked.scope} Check again after editing.</p>
      </article>}
    </section>
    <p className="small dim">Reported build receipts · no flash or physical acceptance inferred. Match the displayed sketch and board yourself.</p>
    {evidence.isPending ? <p role="status">Loading build evidence…</p> : evidence.isError ? <p role="alert">Build evidence unavailable. Return to Evidence to refresh.</p> : receipts.length === 0 ? <p className="small">No validated-format build receipts attached yet.</p> : <div className="toolchain-receipts">{receipts.map(({item, receipt}) => <article key={item.id} className="evidence-card toolchain-receipt" aria-label={`Build receipt ${item.id}`}>
      <div className="row-between"><strong>{receipt.success ? "Reported build succeeded" : "Reported build failed"}</strong><span className="kv-inline">Exit {receipt.exit_code}</span></div>
      <p className="small">{receipt.sketch} · {receipt.board_fqbn}</p>
      <p className="small"><strong>{FAILURE_LABEL[receipt.error_class]}</strong></p>
      {checked && <p className="small"><strong>{receipt.source_scope!=="sketch-tree"||receipt.sketch!==checked.sketch_path.split("/").pop()+".ino"?
        "Not comparable to this sketch-tree check":receipt.source_sha256===checked.source_sha256?"Saved bytes match reported fingerprint":"Saved bytes differ from reported fingerprint"}</strong> · not a fresh build result</p>}
      {savedBoard && <p className="small dim">{receipt.board_fqbn===savedBoard.board?"Board matches last saved context":"Board differs from last saved Arduino context"}</p>}

      <p className="small dim">{formatTime(receipt.recorded_at)} · {receipt.tool} {receipt.tool_version} · core {receipt.platform_version ?? "unknown"}</p>
      <p className="small dim">Wrapper reports no upload invocation · physical test not performed · {item.include_in_ai_context ? "eligible for AI context review" : "excluded from AI context"}</p>
      <details><summary>Source fingerprint (reported)</summary><p className="small mono">SHA-256 ({receipt.source_scope ?? "legacy scope unknown"}): {receipt.source_sha256}</p><p className="small dim">Not an attestation of dependencies, current source or hardware.</p></details>
      <button className="small" onClick={() => selectEvidence(item.id)}>Inspect local receipt #{item.id}</button>
    </article>)}</div>}
    <ArduinoBenchmarkPanel projectId={projectId} firmwarePath={firmwarePath} receipts={receipts}
      savedReceipts={(evidence.data??[]).filter(item=>item.project_id===projectId&&!item.deleted_at&&item.title==="Arduino compile benchmark"&&item.mime_type==="application/json"&&item.extraction_status==="complete")} />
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
