"use client";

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
        <RecoveryGatesTable proof={incident?.recovery_proof} />
        <div className="bento-2">
          <div className="kpi-card">
            <span className="kpi-label">Sealed Manifest Integrity</span>
            <div className="kpi-value" style={{ fontSize: 18 }}>
              <StatusBadge status={incident?.proof_integrity?.valid ? "PASS" : incident?.proof_integrity ? "FAIL" : "STANDBY"} />
            </div>
            <span className="kpi-sub">{incident?.proof_integrity?.meaning || "Run an incident to seal SHA-256 proof manifest."}</span>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Independent Gate Recomputation</span>
            <div className="kpi-value" style={{ fontSize: 18 }}>
              <StatusBadge status={incident?.proof_recomputed?.valid ? "PASS" : incident?.proof_recomputed ? "FAIL" : "STANDBY"} />
            </div>
            <span className="kpi-sub">
              {incident?.proof_recomputed?.decision
                ? `Recomputed decision: ${incident.proof_recomputed.decision}`
                : "Recomputes canary metrics directly from raw samples."}
            </span>
          </div>
        </div>
        {proofCheck != null && (
          <div>
            <span className="kpi-label">{incident?.mode === "demo" ? "Simulated proof output" : `Live /v1/proofs/${incident?.id} verification output`}</span>
            <pre className="raw" style={{ marginTop: 6 }}>
              {JSON.stringify(proofCheck, null, 2)}
            </pre>
          </div>
        )}
      </div>
    </div>
  );
}
