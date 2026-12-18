"use client";

import ReplaySummary from "../components/replay-summary";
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
  const manifestStatus =
    integrity?.valid === false ? "Manifest verification failed." :
    !integrity?.valid ? "Manifest verification pending." :
    integrity.authenticated ? "HMAC-SHA256 verified the manifest and file inventory." :
    "File integrity checked without an authenticated signature.";
  const notRun = incident?.status === "ESCALATED" && !incident.recovery_proof && integrity?.valid !== false;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="card">
        <div className="card-head">
          <h2>Recovery Gates &amp; Independent Proof Verification</h2>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <StatusBadge status={notRun ? "NOT RUN" : integrity?.valid === false || recomputed?.valid === false ? "FAIL" : recomputed?.decision ?? incident?.recovery_proof?.decision} />
            <button className="btn btn-primary" disabled={!canVerify} onClick={onVerifyProof}>
              Recompute &amp; Verify Proof
            </button>
          </div>
        </div>
        <p className="muted">
          {fresh ? "Rechecked from saved files" : "Run evidence"} &middot; {manifestStatus}{" "}
          Recomputing the gates uses saved samples without rerunning the service.
        </p>
        {incident && <p className="mono">Run {incident.id} · Patch source {incident.repair?.patch_provider || "unavailable"}</p>}
        {incident?.after_tests?.runner && <p className="muted">Contract runner · {
          incident.after_tests.runner==="hosted_docker_container" ? "Docker worker" :
          incident.after_tests.runner==="restricted_docker_container" ? "Docker container" : "Local AST interpreter"
        }</p>}
        {incident?.after_tests?.execution_id && <div className="kpi-card">
          <span className="kpi-label">Docker execution</span>
          <p className="mono">{incident.after_tests.execution_id}</p>
          <p>Baseline exit {incident.after_tests.baseline?.exit_code} · Candidate exit {incident.after_tests.candidate?.exit_code}</p>
          <small>Each contract test runs in a fresh process inside a dedicated Docker container.</small>
        </div>}
        {incident?.docker_receipt && <details><summary>Matched Docker CI result · baseline failed, repair passed</summary>
          <p>Live checks ran on this API worker. The stored container check used exactly the same baseline, candidate and contract.</p>
          <p><a target="_blank" rel="noreferrer" href={"https://github.com/Iamjustadityagupta/redwater-ai-oncall-automate/actions/runs/" + incident.docker_receipt.run}>
            View Docker CI run #{incident.docker_receipt.run}</a> · Commit <code>{incident.docker_receipt.commit?.slice(0, 10)}</code></p>
          <pre className="raw">{JSON.stringify(incident.docker_receipt,null,2)}</pre>
        </details>}
        {notRun && <p>Repair stopped before the recovery gate. Start a fresh local run from Command Center to collect canary results.</p>}
        {!notRun && (integrity?.valid === false || recomputed?.valid === false) && <div className="notice-err" role="alert">Verification failed. Treat the original measurements below as unverified.</div>}
        {incident && <ReplaySummary incident={incident} expanded />}
        {incident?.sponsor_receipts?.keploy?.http_requests && <p>Keploy recorded {incident.sponsor_receipts.keploy.http_requests} candidate HTTP requests.</p>}
        <RecoveryGatesTable proof={incident?.recovery_proof} />
        <div className="bento-2">
          <div className="kpi-card">
            <span className="kpi-label">Manifest Integrity</span>
            <div className="kpi-value" style={{ fontSize: 18 }}>
              <StatusBadge status={integrity?.valid ? "PASS" : integrity ? "FAIL" : "STANDBY"} />
            </div>
            <span className="kpi-sub">{integrity?.meaning || "Run an incident to generate an authenticated manifest."}</span>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Independent Gate Recomputation</span>
            <div className="kpi-value" style={{ fontSize: 18 }}>
              <StatusBadge status={notRun ? "NOT RUN" : recomputed?.valid ? recomputed.decision : recomputed ? "FAIL" : "STANDBY"} />
            </div>
            <span className="kpi-sub">
              {recomputed?.decision
                ? `Recomputed decision: ${recomputed.decision}`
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
