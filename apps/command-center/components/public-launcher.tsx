"use client";
import { useState } from "react";
import { hosted, presets } from "../app/public-workspace";

export default function PublicLauncher({onClose,onRun,onInspect}:{
  onClose:()=>void; onRun:(target:string,mode:string)=>void; onInspect:()=>void;
}) {
  const [preset,setPreset]=useState("wrong-env-config");
  const [failure,setFailure]=useState("none");
  return <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Run a controlled incident"
    onKeyDown={e=>{if(e.key==="Escape")onClose()}}>
    <div className="modal-card">
      <div className="card-head">
        <h2>{hosted ? "Run a controlled incident" : "Saved incidents"}</h2>
        <button className="btn" onClick={onClose}>Close</button>
      </div>
      {hosted ? <>
        <div className="field">
          <label htmlFor="public-scenario">Seeded incident scenario</label>
          <select autoFocus id="public-scenario" value={preset} onChange={e=>setPreset(e.target.value)}>
            {presets.map(item=><option key={item.id} value={item.scenario_id}>{item.service} · {item.scenario_title}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="public-drill">Recovery mode</label>
          <select id="public-drill" value={failure} onChange={e=>setFailure(e.target.value)}>
            <option value="none">Normal recovery</option>
            <option value="bad-patch">Block an ineffective patch</option>
            <option value="rollback">Roll back after a regression</option>
          </select>
        </div>
        <small>Each run starts a synthetic service and checks the built-in repair with real HTTP requests. No model key or repository access is used.</small>
      </> : <p>This deployment has no worker configured. Inspect the seven saved runs.</p>}
      <div className="actions">
        <button className="btn" onClick={onInspect}>View saved runs</button>
        {hosted && <button className="btn btn-primary" onClick={()=>onRun(preset,failure)}>Run Controlled Incident</button>}
      </div>
    </div>
  </div>
}
