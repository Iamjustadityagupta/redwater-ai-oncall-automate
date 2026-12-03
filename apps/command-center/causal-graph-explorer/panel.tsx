"use client";

import type { Incident } from "../app/types";
import { DependencyMapSVG } from "../components/shared";

export default function View({ incident }: { incident: Incident | null }) {
  return (
    <div className="card">
      <div className="card-head">
        <h2>Causal Graph &amp; Service Dependency Map</h2>
      </div>
      <DependencyMapSVG incident={incident} />
      {incident?.evidence?.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Evidence ID</th>
                <th>Path</th>
                <th>Bytes</th>
                <th>SHA-256</th>
              </tr>
            </thead>
            <tbody>
              {incident.evidence.map((ev, idx) => (
                <tr key={idx}>
                  <td className="mono">{ev.id}</td>
                  <td className="mono">{ev.path}</td>
                  <td>{ev.bytes ?? "—"}</td>
                  <td className="mono">{ev.sha256 ? `${ev.sha256.slice(0, 16)}…` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="muted">No evidence records collected yet.</p>
      )}
    </div>
  );
}
