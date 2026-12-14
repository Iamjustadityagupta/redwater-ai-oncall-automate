"use client";

import { useEffect, useState } from "react";
import type { MetricSummary, RecoveryGateItem } from "../app/types";
import { DiffViewer, RecoveryGatesTable, StatusBadge } from "./shared";

type Sample = {
  id: string; title: string; status: string; elapsed: number; candidate: MetricSummary;
  reference: MetricSummary; rollback?: MetricSummary; budget: number; gates: RecoveryGateItem[];
  diff: string; cause: string;
};

export function ProbeComparison({candidate, reference, rollback, budget}: {
  candidate: MetricSummary; reference: MetricSummary; rollback?: MetricSummary; budget: number;
}) {
  const series = [
    {name:"Reference", metric:reference}, {name:"Candidate", metric:candidate},
    ...(rollback ? [{name:"Restored",metric:rollback}] : [])
  ];
  const high = Math.max(1, budget, ...series.map(s => s.metric.p95_latency_ms ?? 0)) * 1.08;
  return <div className="probe-chart" aria-label="Latency by revision">
    <div className="card-head"><h2>p95 latency</h2><small>Base budget {budget} ms</small></div>
    {series.map(({name,metric}) => {
      const value = metric.p95_latency_ms;
      return <div className="probe-line" key={name}>
        <span>{name}<small>{metric.correct_responses}/{metric.requests} correct</small></span>
        <div className="meter" aria-hidden="true">
          <i style={{width:((value ?? 0)/high*100)+"%",background:(value ?? 0)>budget?"var(--amber)":"var(--emerald)"}}/>
          <em style={{left:(budget/high*100)+"%"}}/>
        </div>
        <strong>{value == null ? "—" : value.toFixed(1)+" ms"}</strong>
      </div>;
    })}
    <small>Dashed line marks the base budget. The candidate gate also accounts for reference latency.</small>
  </div>;
}

export default function Rehearsal({request,bundled=false}: {bundled?:boolean;request:<T>(path:string)=>Promise<T>}) {
  const [rows,setRows] = useState<Sample[]>([]);
  const [selected,select] = useState(0);
  const [error,setError] = useState("");
  const [revision,refresh] = useState(0);
  useEffect(()=>{
    let alive=true;
    setRows([]); setError("");
    request<Sample[]>("rehearsal").then(data=>{if(alive)setRows(data);})
      .catch(e=>{if(alive)setError(String(e));});
    return ()=>{alive=false;};
  },[request,revision]);
  const run=rows[selected];
  return <>
    <div className="card-head">
      <div><small className="eyebrow">RECORDED RUNS / OFFLINE</small>
        <h2>{rows.length ? rows.filter(r=>r.status==="RESOLVED").length+" recoveries · 1 rollback" : "Rehearsal archive"}</h2>
        <p className="muted">{bundled ? "Bundled measurements from the verified offline benchmark." : "Saved samples rechecked on open."} Fixture repairs only. No live changes.</p>
      </div>
      {!bundled && <button className="btn" disabled={!error&&!rows.length} onClick={()=>refresh(n=>n+1)}>Recheck archive</button>}
    </div>
    {error ? <div className="notice-err" role="alert">{error}</div> : !run ? <p role="status">Checking manifests and replaying gates…</p> :
      <div className="archive">
        <div className="run-list" role="group" aria-label="Recorded incidents">{rows.map((row,i)=>
          <button key={row.id} aria-pressed={i===selected} onClick={()=>select(i)}>
            <span>{row.rollback ? "Checkout rollback" : row.title}</span>
            <small>{row.elapsed.toFixed(1)} s · {row.status.replaceAll("_"," ")}</small>
          </button>)}</div>
        <section className="card" aria-live="polite">
          <div className="card-head"><h2>{run.rollback?"Checkout rollback":run.title}</h2><StatusBadge status={run.status}/></div>
          <p>{run.cause}</p>
          <ProbeComparison {...run}/>
          {run.rollback && <p className="roll-note">The candidate returned correct values too slowly. The controller restored the known-good revision and checked ten more requests.</p>}
          <RecoveryGatesTable proof={{gates:run.gates}}/>
          <details><summary>Inspect repair diff</summary><DiffViewer diff={run.diff} allowSplit/></details>
          <small>Run {run.id} · Unsigned manifest · Files and measurements checked locally</small>
        </section>
      </div>}
  </>;
}
