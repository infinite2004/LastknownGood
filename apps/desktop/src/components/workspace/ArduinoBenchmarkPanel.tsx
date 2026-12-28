import { LocalReadback } from "../LocalReadback";
import { useState } from "react";
import type { Evidence } from "@shared/api";
import { useCompareArduinoBuilds, useSaveArduinoBenchmark } from "../../api/hooks";
import type { BuildReceipt } from "./buildReceipt";
import { matchesArduinoSketch } from "./arduinoContext";
import { useUiStore } from "../../stores/ui";
import { formatTime } from "../format";

type Entry = {item:Evidence; receipt:BuildReceipt};
export function ArduinoBenchmarkPanel({projectId,firmwarePath,receipts,savedReceipts}:{projectId:number; firmwarePath:string|null; receipts:Entry[];savedReceipts:Evidence[]}) {
  const [baseline,setBaseline]=useState<number|null>(null);
  const [candidate,setCandidate]=useState<number|null>(null);
  const comparison=useCompareArduinoBuilds(projectId);
  const save=useSaveArduinoBenchmark(projectId);
  const selectEvidence=useUiStore(s=>s.selectEvidence);
  const name=firmwarePath?.replace(/\/+$/,"").split("/").pop();
  const available=receipts.filter(r=>r.item.project_id===projectId && !!name && r.receipt.sketch===name+".ino");
  const good=available.filter(r=>r.receipt.success);
  const ready=good.some(r=>r.item.id===baseline)&&available.some(r=>r.item.id===candidate)&&baseline!==candidate;
  const result=comparison.data?.project_id===projectId && matchesArduinoSketch(firmwarePath,comparison.data.sketch_path)
    && comparison.data.baseline_evidence_id===baseline && comparison.data.candidate_evidence_id===candidate && ready ?comparison.data:null;
  const label=(r:Entry)=>`#${r.item.id} · ${r.receipt.success?"Reported success":"Reported failure"} · ${r.receipt.board_fqbn} · ${formatTime(r.receipt.recorded_at)}`;
  const versions={same_reported:"Reported board and toolchain versions match",different:"Different reported board or toolchain",unverified:"Board/toolchain match not established"};
  const source={same:"Reported saved source fingerprints match",changed:"Reported saved source fingerprints differ",not_comparable:"Source fingerprints are not comparable"};
  const current={match:"Candidate matches saved bytes at comparison time",changed:"Candidate differs from saved bytes at comparison time",unavailable:"Current saved source could not be compared"};
  return <section className="section-gap" aria-label="Arduino compile benchmark">
    <h3>Compile benchmark</h3>
    <p className="small dim">Compare two local compile receipts. A reported successful build is not a physical known-good checkpoint. No compile or upload is performed here.</p>
    {available.length<2 || good.length===0 ? <p className="small dim">Attach a reported successful compile and a second receipt for this linked sketch to compare them.</p> :
      <div className="section-gap">
        <label>Compile-success baseline
          <select value={baseline??""} onChange={event=>{const value=Number(event.target.value)||null;setBaseline(value);if(candidate===value)setCandidate(null);comparison.reset();save.reset();}}>
            <option value="">Choose a successful receipt</option>{good.map(r=><option key={r.item.id} value={r.item.id}>{label(r)}</option>)}
          </select>
        </label>
        <label>Candidate build
          <select value={candidate??""} onChange={event=>{setCandidate(Number(event.target.value)||null);comparison.reset();save.reset();}}>
            <option value="">Choose a different receipt</option>{available.filter(r=>r.item.id!==baseline).map(r=><option key={r.item.id} value={r.item.id}>{label(r)}</option>)}
          </select>
        </label>
        <button disabled={!ready||comparison.isPending} onClick={()=>{if(baseline!==null&&candidate!==null) comparison.mutate({baseline_evidence_id:baseline,candidate_evidence_id:candidate});}}>
          {comparison.isPending?"Comparing…":"Compare compile receipts"}
        </button>
      </div>}
    {comparison.isError&&ready&&<p role="alert" className="small callout error">{comparison.error.message}</p>}
    {result&&<article className="evidence-card" aria-label="Compile benchmark result">
      <div className="row-between"><strong>{result.candidate_outcome==="reported_failure"?"Candidate reported build failure":"Candidate reported build success"}</strong><span className="kv-inline">#{result.baseline_evidence_id} → #{result.candidate_evidence_id}</span></div>
      <p className="small">{versions[result.toolchain_relation]}</p>
      <p className="small">{source[result.source_relation]}</p>
      {result.manifest_available?<dl className="readout">
        <dt>Added</dt><dd>{result.added_files.join(", ")||"None"}</dd>
        <dt>Removed</dt><dd>{result.removed_files.join(", ")||"None"}</dd>
        <dt>Changed</dt><dd>{result.changed_files.join(", ")||"None"}</dd>
      </dl>:<p className="small dim">Complete manifests unavailable; exact changed files cannot be established.</p>}
      <p className="small dim">{current[result.candidate_saved_bytes]}. Check again after edits.</p>
      <h4>Next safe test</h4><p>{result.next_safe_test}</p>
      <LocalReadback key={result.comparison_sha256} text={`Reported compile comparison. ${versions[result.toolchain_relation]}. ${current[result.candidate_saved_bytes]}. ${result.next_safe_test} No hardware result has been verified.`} />
      <button disabled={save.isPending} onClick={()=>save.mutate({baseline_evidence_id:result.baseline_evidence_id,candidate_evidence_id:result.candidate_evidence_id,comparison_sha256:result.comparison_sha256})}>
        {save.isPending?"Saving…":"Save benchmark to project"}
      </button>
      {save.isSuccess&&save.variables.comparison_sha256===result.comparison_sha256&&save.data.project_id===projectId&&<p role="status" className="small">Benchmark evidence #{save.data.id} saved locally; AI sharing off on new evidence.</p>}
      {save.isError&&save.variables?.comparison_sha256===result.comparison_sha256&&<p role="alert" className="small callout error">{save.error.message}</p>}
      <details><summary>Evidence limits</summary><ul className="small">{result.limitations.map(limit=><li key={limit}>{limit}</li>)}</ul></details>
    </article>}
    {savedReceipts.length>0&&<details className="section-gap"><summary>Saved benchmark evidence ({savedReceipts.length})</summary>
      {savedReceipts.map(item=><p className="small" key={item.id}>{formatTime(item.created_at)} · <button onClick={()=>selectEvidence(item.id)}>Inspect saved benchmark #{item.id}</button></p>)}
    </details>}
  </section>;
}
