"use client";

import type { Incident } from "../app/types";
import { StatusBadge } from "../components/shared";
import { outcome } from "../components/outcome";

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
  return (
    <div className="card">
      <div className="card-head">
        <h2>Incident Memory &amp; Run History</h2>
        {canLoad && <button className="btn btn-primary" onClick={onLoadHistory}>
          Refresh History
        </button>}
      </div>
      {!history ? (
        <p className="muted">Click Refresh History to load sealed runs from the API.</p>
      ) : history.length === 0 ? (
        <p className="muted">No incidents recorded yet.</p>
      ) : (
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
              {history.map((inc) => (
                <tr key={inc.id}>
                  <td className="mono">{inc.id}</td>
                  <td className="mono">{inc.scenario_id || "checkout-legacy"}</td>
                  <td>{inc.service || "checkout"}</td>
                  <td><StatusBadge status={outcome(inc)} /></td>
                  <td className="mono">{inc.elapsed_seconds != null ? `${inc.elapsed_seconds}s` : "—"}</td>
                  <td><StatusBadge status={inc.proof_integrity?.valid === false ? "FAIL" : !inc.recovery_proof ? "NOT RUN" :
                    inc.proof_integrity?.valid && inc.proof_recomputed?.valid ? inc.proof_recomputed.decision : "Unverified"} /></td>
                  <td>
                    <button className="btn" onClick={() => onInspectIncident(inc)}>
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
