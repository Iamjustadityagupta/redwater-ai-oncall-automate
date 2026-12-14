"use client";

import { useState } from "react";
import type { Incident } from "../app/types";
import { StatusBadge } from "../components/shared";

export default function View({
  history,
  onLoadHistory,
  onInspectIncident,
  canLoad,
}: {
  history: Incident[] | null;
  onLoadHistory: () => void;
  onInspectIncident: (inc: Incident) => void;
  canLoad: boolean;
}) {
  const [term,setTerm]=useState("");
  const [status,setStatus]=useState("");
  const matches=(history||[]).filter(r=>(!status || r.status===status) &&
    [r.id,r.scenario_id,r.service,r.scenario_title].join(" ").toLowerCase().includes(term.trim().toLowerCase()));
  return (
    <div className="card">
      <div className="card-head">
        <h2>Incident Memory &amp; Run History</h2>
        <button className="btn btn-primary" disabled={!canLoad} onClick={onLoadHistory}>
          Refresh History
        </button>
      </div>
      <div className="filters">
        <input type="search" aria-label="Search history" placeholder="Search service, scenario or ID" value={term} onChange={e=>setTerm(e.target.value)}/>
        <select aria-label="Filter by outcome" value={status} onChange={e=>setStatus(e.target.value)}>
          <option value="">All outcomes</option>
          {Array.from(new Set(history?.map(r=>r.status))).map(s=><option key={s}>{s}</option>)}
        </select>
        <small role="status">{matches.length} of {history?.length ?? 0} recent runs</small>
      </div>
      {!history ? (
        <p className="muted">Click Refresh History to load sealed runs from the API.</p>
      ) : history.length === 0 ? (
        <p className="muted">No incidents recorded yet.</p>
      ) : !matches.length ? <p>No matching runs. Clear the search or change the outcome.</p> : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Incident ID</th>
                <th>Scenario</th>
                <th>Service</th>
                <th>Status</th>
                <th>Duration</th>
                <th>Proof</th>
                <th>Inspect</th>
              </tr>
            </thead>
            <tbody>
              {matches.map((inc) => (
                <tr key={inc.id}>
                  <td className="mono">{inc.id}</td>
                  <td className="mono">{inc.scenario_id || "checkout-legacy"}</td>
                  <td>{inc.service || "checkout"}</td>
                  <td><StatusBadge status={inc.status} /></td>
                  <td className="mono">{inc.elapsed_seconds != null ? `${inc.elapsed_seconds}s` : "—"}</td>
                  <td><StatusBadge status={inc.proof_integrity?.valid === false ? "FAIL" : inc.proof_recomputed?.valid ? "PASS" : inc.canary ? "FAIL" : "NO CANARY"} /></td>
                  <td>
                    <button className="btn" disabled={!canLoad} aria-label={"Open run "+inc.id} onClick={() => onInspectIncident(inc)}>
                      Open
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
