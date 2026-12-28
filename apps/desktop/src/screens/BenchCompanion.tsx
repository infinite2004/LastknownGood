import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useEvidence, useProjectState, useUploadEvidence } from "../api/hooks";
import { setBenchOverlay } from "../api/native";
import { parseBuildReceipt } from "../components/workspace/buildReceipt";
import { describeError, formatTime } from "../components/format";
import { readBenchPreference, writeBenchPreference } from "../stores/benchPreference";

export function BenchCompanion({projectId, windowError, pinned}: {projectId: number; windowError: string; pinned: boolean}) {
  const navigate = useNavigate();
  const state = useProjectState(projectId);
  const evidence = useEvidence(projectId);
  const upload = useUploadEvidence(projectId);
  const [output, setOutput] = useState("");
  const [remember,setRemember]=useState(()=>readBenchPreference()===projectId);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [uncertain, setUncertain] = useState(false);
  const lock = useRef(false);
  const [busy, setBusy] = useState(false);
  const project = state.data?.project.id === projectId ? state.data.project : null;
  const receipts = (evidence.data ?? []).filter(item=>item.project_id === projectId && !item.deleted_at && item.extraction_status === "complete" && item.mime_type === "application/json")
    .flatMap(item=>{const receipt=parseBuildReceipt(item.extracted_text);return receipt?[{item,receipt}]:[];}).sort((a,b)=>b.item.id-a.item.id);
  const latest=receipts[0];
  const goWorkspace = async () => {
    if (lock.current) return;
    lock.current=true;setBusy(true);setError("");
    try {await setBenchOverlay(false);void navigate(`/projects/${projectId}`);}
    catch{void navigate(`/projects/${projectId}`);}
    finally{lock.current=false;setBusy(false);}
  };
  const saveOutput = async () => {
    if (!project || lock.current || uncertain || !output.trim() || output.length > 12000) return;
    lock.current=true;setBusy(true);setError("");setMessage("");
    const body = new FormData();
    const json = JSON.stringify({format:"lkg-arduino-output-v1",origin:"operator_paste",output});
    body.append("file",new File([json],"arduino-output.json",{type:"application/json"}));
    body.append("type","serial_log");body.append("title","Arduino output (operator pasted)");
    body.append("background","true");body.append("include_in_ai_context","false");
    try {
      const saved=await upload.mutateAsync(body);
      if(saved.project_id!==projectId || !Number.isSafeInteger(saved.id) || saved.id<1)throw new Error("Unexpected project in receipt response.");
      void evidence.refetch();
      setOutput("");setMessage(`Evidence #${saved.id} saved locally. Review it in the full workspace before AI use.`);
    } catch(failure){setError(describeError(failure));setUncertain(true);}
    finally{lock.current=false;setBusy(false);}
  };
  return <main className="bench-companion" aria-label="Bench companion">
    <header className="bench-header">
      <div className="wordmark">LastKnown<em>Good</em></div>
      <button type="button" disabled={busy} onClick={()=>void goWorkspace()}>Full workspace</button>
    </header>
    <div className="bench-status"><span className="nav-eyebrow">ARDUINO BENCH COMPANION</span><span className="kv-inline">{pinned ? "Pinned mode" : window.__TAURI__ && !windowError ? "Opening companion" : "Preview"}</span></div>
    {windowError && <p role="alert" className="callout error">{windowError}</p>}
    {!project ? <p role={state.isError?"alert":"status"}>{state.isError?"Linked project unavailable.":"Loading linked project…"}</p> : <>
      <section className="bench-card">
        <span className="small dim">Linked LastKnownGood project</span>
        <h2>{project.name}</h2>
        <p className="small mono">{project.firmware_path ?? "No sketch folder linked"}</p>
        <p className="small"><span className={`led ${state.data?.serial_connected?"on":""}`}><span className="lamp" aria-hidden="true"/>{state.data?.serial_connected?"LastKnownGood serial connected":"LastKnownGood serial idle"}</span></p>
        <p className="small dim">Linked project, not live IDE detection. Disconnect serial before upload.</p>
        {window.__TAURI__ && <label className="small check"><input type="checkbox" checked={remember} onChange={e=>{
          if(writeBenchPreference(e.target.checked?projectId:null))setRemember(e.target.checked);
          else setError("Could not save launch preference.");
        }}/> Reopen companion for this project on launch</label>}
      </section>
      <section className="bench-card" aria-label="Latest reported build">
        <span className="small dim">Latest attached build receipt</span>
        {evidence.isError?<p role="alert">Build receipts unavailable.</p>:evidence.isPending?<p>Loading…</p>:latest?<>
          <h3 className={latest.receipt.success?"bench-good":"bench-attention"}>{latest.receipt.success?"Reported compile succeeded":"Reported compile failed"}</h3>
          <p className="small">{latest.receipt.sketch} · {latest.receipt.board_fqbn}</p>
          <p className="small">{latest.receipt.error_class==="host_toolchain_architecture"?"Host compiler architecture issue. Diagnose the toolchain before wiring.":latest.receipt.success?"Compile ≠ upload or hardware success.":"Review the original external build result before changing hardware."}</p>
          <p className="small dim">{formatTime(latest.receipt.recorded_at)} · not verified against current source</p>
        </>:<p className="small">No build receipt yet. Use Verify in Arduino normally and capture its output when needed.</p>}
      </section>
      <section className="bench-card">
        <label className="field">Paste Arduino output<textarea value={output} rows={3} onChange={e=>setOutput(e.target.value)} disabled={busy || uncertain} placeholder="Copy the Arduino Output console and paste here…"/></label>
        <p className="small dim">Explicit local paste only. No upload, clipboard monitoring or AI transmission.</p>
        <button className="primary" disabled={busy || uncertain || !output.trim() || output.length>12000} onClick={()=>void saveOutput()}>Save output locally</button>
        {output.length>12000&&<p role="alert" className="small">Output exceeds 12,000 characters. Select a shorter excerpt; nothing has been truncated or saved.</p>}
        {uncertain&&<p className="small dim">Check Evidence in the full workspace before attempting another save.</p>}
        {message&&<p role="status" className="small">{message}</p>}
      </section>
    </>}
    {error&&<p role="alert" className="callout error">{error}</p>}
  </main>;
}
