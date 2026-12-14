"use client";

import { ProbeComparison } from "../components/rehearsal";
import type { Incident } from "../app/types";
import { RecoveryGatesTable, StatusBadge } from "../components/shared";

export default function View({
  incident,
  proofCheck,
  onVerifyProof,
  canVerify,
}: {
  incident: Incident | null;
  proofCheck: unknown;
  onVerifyProof: () => void;
  canVerify: boolean;
}) {
  const result = proofCheck as {incidentId?:string;integrity?:Incident["proof_integrity"];recomputed?:Incident["proof_recomputed"]}|null;
  const fresh = result && result.incidentId === incident?.id ? result : null;
  const integrity = fresh ? fresh.integrity : incident?.proof_integrity;
  const recomputed = fresh ? fresh.recomputed : incident?.proof_recomputed;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="card">
        <div className="card-head">
          <h2>Recovery Gates &amp; Independent Proof Verification</h2>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <StatusBadge status={incident?.recovery_proof?.decision} />
            <button className="btn btn-primary" disabled={!canVerify} onClick={onVerifyProof}>
              Recompute &amp; Verify Proof
            </button>
          </div>
        </div>
        <p className="muted">{fresh ? "Rechecked from saved files" : "Recorded at run time"} · An unsigned SHA-256 manifest checks file integrity. Recalculation checks the saved samples. Neither reruns the service.</p>
        {incident && <section className="source-strip" role="status">
          <strong>{incident.status.replaceAll("_"," ")}</strong>
          <span>Candidate {incident.canary?.candidate?.requests ?? "—"} probes</span>
          <span>Reference {incident.canary?.reference?.requests ?? "—"} probes</span>
          {incident.latency_budget_ms != null && <span>Base budget {incident.latency_budget_ms} ms</span>}
          {incident.rollback && <strong>Restoration {incident.rollback.correct_responses}/{incident.rollback.requests} correct · p95 {incident.rollback.p95_latency_ms} ms</strong>}
          {integrity?.valid === false || recomputed?.valid === false ?
            <span role="alert">{integrity?.errors?.join(" · ") || recomputed?.reason || "Proof unavailable"}</span>
            : <span>{incident.status === "ROLLED_BACK" ? "Candidate rejected. The service returned to the known-good revision." : incident.recovery_proof?.action}</span>}
        </section>}
        {incident?.canary?.candidate && incident.canary.reference && incident.latency_budget_ms &&
          <ProbeComparison candidate={incident.canary.candidate} reference={incident.canary.reference} rollback={incident.rollback} budget={incident.latency_budget_ms}/>}
        <RecoveryGatesTable proof={incident?.recovery_proof} />
        <div className="bento-2">
          <div className="kpi-card">
            <span className="kpi-label">Sealed Manifest Integrity</span>
            <div className="kpi-value" style={{ fontSize: 18 }}>
              <StatusBadge status={integrity?.valid ? "PASS" : integrity ? "FAIL" : "STANDBY"} />
            </div>
            <span className="kpi-sub">{integrity?.meaning || "Run an incident to seal SHA-256 proof manifest."}</span>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Saved decision matches replay</span>
            <div className="kpi-value" style={{ fontSize: 18 }}>
              <StatusBadge status={recomputed?.valid ? "PASS" : recomputed ? "FAIL" : "STANDBY"} />
            </div>
            <span className="kpi-sub">
              {recomputed?.decision
                ? `Candidate decision: ${recomputed.decision}`
                : "Recomputes canary metrics directly from raw samples."}
            </span>
          </div>
        </div>
        {fresh != null && (
          <div>
            <span className="kpi-label">{`Live /v1/proofs/${incident?.id} verification output`}</span>
            <pre className="raw" style={{ marginTop: 6 }}>
              {JSON.stringify(proofCheck, null, 2)}
            </pre>
          </div>
        )}
      </div>
    </div>
  );
}
