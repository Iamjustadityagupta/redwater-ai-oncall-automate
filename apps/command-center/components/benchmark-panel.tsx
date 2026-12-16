"use client";

import { useState } from "react";
import type { ApiState, BenchmarkSummary } from "../app/types";
import { StatusBadge } from "./shared";

type Mode = "offline" | "ollama";
type Props = {
  liveOllama: boolean;
  benchmark: BenchmarkSummary | null;
  progress: ApiState["benchmark_progress"];
  busy: boolean;
  canRun: boolean;
  onRunBenchmark: (mode: Mode) => void;
  onInspect: (id: string) => void;
};

export default function BenchmarkPanel({benchmark:b, liveOllama, progress, busy, canRun, onRunBenchmark, onInspect}: Props) {
  const [mode, setMode] = useState<Mode>("offline");
  const drill = b?.rollback_safety_drill;
  const total = b?.total_incidents;
  const ready = Boolean(b?.runs?.length);
  function download() {
    const json = JSON.stringify(b, (key,value)=>key==="folder" ? undefined : value, 2);
    const url = URL.createObjectURL(new Blob([json], {type:"application/json"}));
    const a = document.createElement("a");
    a.href=url;
    a.download="aegis-"+b?.provider+"-report.json";
    a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  return <div className="bench-stack">
    <section className="card">
      <div className="card-head">
        <h2>Six incidents and a rollback drill</h2>
        <button className="btn btn-primary" disabled={!canRun || busy} onClick={()=>onRunBenchmark(mode)}>
          {progress ? "Running…" : "Run Benchmark"}
        </button>
      </div>
      <div className="mode-choice" role="group" aria-label="Benchmark provider">
        <button disabled={busy} aria-pressed={mode==="offline"} onClick={()=>setMode("offline")}>
          <b>Offline</b>Known repairs for a repeatable baseline
        </button>
        <button disabled={busy} aria-pressed={mode==="ollama"} onClick={()=>setMode("ollama")}>
          <b>Ollama</b>{liveOllama ? "Local model diagnosis and patch generation" : "Saved reviews with fresh recovery checks"}
        </button>
      </div>
      <p className="muted">{mode==="ollama" ? liveOllama ? "Only verified Ollama patches earn model credit. " : "The worker runs local checks using bundled repairs and saved Ollama reviews. Model patch credit remains zero. " : "Offline diagnoses come from the scenario definitions. "}The rollback drill always uses a known offline patch.</p>
      {progress && <div role="status">
        {progress.provider} · Step {progress.done+1} of {progress.total} · {progress.label}
        <progress max={progress.total} value={progress.done} style={{width:"100%",accentColor:"#18bd91"}}/>
      </div>}
    </section>
    {ready && b && <section className="card">
      <div className="card-head">
        <h2>{busy ? "Previous report" : "Last completed report"} · {b.provider}</h2>
        <button className="btn" onClick={download}>Export JSON</button>
      </div>
      <div className="bench-kpis">
        {[
          ["Verified recoveries",b.resolved_end_to_end+"/"+total,"Contract, recovery and proof"],
          [b.provider==="ollama"?"Verified Ollama patches":"Contracts passed",(b.provider==="ollama"?b.ollama_verified:b.fixed_with_passing_tests)+"/"+total,b.provider==="ollama"?"Model attribution required":"Known repairs"],
          ["Mean recovery time",b.mean_resolution_seconds==null?"—":b.mean_resolution_seconds+"s","Verified runs only"],
          ["Rollback drill",drill?.rolled_back_cleanly?"Passed":"Review",drill?.status+" · "+drill?.elapsed_seconds+"s"],
        ].map(([title,value,hint])=><div key={title} className="kpi-card">
          <span className="kpi-label">{title}</span><div className="kpi-value">{value}</div><span className="kpi-sub">{hint}</span>
        </div>)}
      </div>
      <div className="table-wrap"><table>
        <thead><tr>{["Scenario","Diagnosis","Patch source","Outcome","Contract","Proof","Time","Evidence"].map(h=><th key={h}>{h}</th>)}</tr></thead>
        <tbody>{b.runs?.map(r=><tr key={r.scenario_id}>
          <td>{r.service}<br/><small className="muted">{r.scenario_id}</small></td>
          <td>{r.diagnosis_source || "—"}</td>
          <td>{r.patch_provider || "None"}</td>
          <td><StatusBadge status={r.status==="RESOLVED" ? (r.verified ? "Recovered" : "Unverified") : r.status}/></td>
          <td><StatusBadge status={r.contract_passed?"PASS":"FAIL"}/></td>
          <td><StatusBadge status={r.proof_valid?"PASS":"FAIL"}/></td>
          <td>{r.elapsed_seconds}s</td>
          <td><button className="btn" disabled={busy} onClick={()=>onInspect(r.incident_id)}>Inspect</button></td>
        </tr>)}</tbody>
      </table></div>
      <p className="muted">Model diagnoses need human review. Proof checks file integrity and recomputation. A valid record can document a failed recovery.</p>
      {drill && <button className="btn" disabled={busy} onClick={()=>onInspect(drill.incident_id)}>Inspect rollback</button>}
    </section>}
  </div>;
}
