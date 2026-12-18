"use client";

import { useState, useEffect } from "react";
import ReviewEvidence from "./evidence";
import { recoveryVerified } from "../components/outcome";
import type { Incident } from "../app/types";
import { DiffViewer, StatusBadge } from "../components/shared";

export default function View({
  incident,
  repo,
  onRepoChange,
  canAct,
  sessionDigest,
  onPlanPr,
  onPublishPr,
  onNotify,
  actionMessage,
}: {
  incident: Incident | null;
  repo: string;
  onRepoChange: (v: string) => void;
  canAct: boolean;
  sessionDigest?: string;
  onPlanPr: (repo: string) => Promise<void>;
  onPublishPr: (repo: string, approvalSha256: string, allowExternal: boolean, confirmation: string) => Promise<void>;
  onNotify: (allowExternal: boolean) => Promise<void>;
  actionMessage: string;
}) {
  const [confirmExternalPr, setConfirmExternalPr] = useState(false);
  const [confirmExternalNotify, setConfirmExternalNotify] = useState(false);
  const [confirmation, setConfirmation] = useState("");
  const [working, setWorking] = useState(false);

  const gh = incident?.sponsor_receipts?.github;
  const n8n = incident?.sponsor_receipts?.n8n;
  const pol = incident?.policy_decision;
  const prDigest = gh?.approval_sha256 || "";
  const repairDigest = incident?.repair?.approval_sha256;
  const keploy = incident?.sponsor_receipts?.keploy;
  const recovered = recoveryVerified(incident);
  const replayReady = keploy?.status === "CLI_EXIT_ZERO" && keploy.exit_code === 0 &&
    keploy.scope === "generated-candidate" && (keploy.http_requests ?? 0) > 0 && Boolean(repairDigest) &&
    keploy.candidate_sha256 === incident?.repair?.candidate_sha256 && keploy.proposal_sha256 === repairDigest;
  useEffect(() => { setConfirmExternalPr(false); setConfirmation(""); }, [prDigest, incident?.id, repo, sessionDigest]);
  const eligible = Boolean(canAct && recovered && replayReady && incident?.proof_integrity?.authenticated && sessionDigest === prDigest && repo.trim() === gh?.repo &&
    gh?.status === "AWAITING_PUBLICATION_APPROVAL" && prDigest && !working);
  const canOpenPr = eligible && confirmExternalPr && confirmation === prDigest.slice(-8);
  const terminal = Boolean(incident && ["RESOLVED", "ESCALATED", "ROLLED_BACK", "INCONCLUSIVE"].includes(incident.status));

  async function runAction(fn: () => Promise<void>) {
    setWorking(true);
    try {
      await fn();
    } finally {
      setWorking(false);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="card">
        <div className="card-head">
          <h2>Review recovery and authorize a draft</h2>
          <StatusBadge status={gh?.status || (pol?.allowed ? "PASS" : incident?.status)} />
        </div>

        <div className="bento-2">
          <div className="kpi-card">
            <span className="kpi-label">Contract Repair Digest (SHA-256)</span>
            <p className="mono" style={{ wordBreak: "break-all", marginTop: 6 }}>
              {repairDigest || "No repair digest recorded yet."}
            </p>
            <span className="kpi-sub">
              Models cannot self-approve. Contract pass is verified independently before Draft PR creation.
            </span>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Publication Plan Digest (SHA-256)</span>
            <p className="mono" style={{ wordBreak: "break-all", marginTop: 6 }}>
              {prDigest || "Enter owner/repo below and click Generate Draft PR Plan."}
            </p>
            {gh?.branch && (
              <span className="mono muted">
                branch: {gh.branch} · target: {gh.target_path || "—"}
              </span>
            )}
            {gh?.url && (
              <p style={{ margin: "6px 0 0" }}>
                <a href={gh.url} target="_blank" rel="noreferrer">
                  Open Draft PR #{gh.number} →
                </a>
              </p>
            )}
          </div>
        </div>

        <p role="status" className="muted">{!recovered
          ? "Planning unlocks after the contract, HTTP replay, reference and candidate canaries, and proof all pass."
          : !replayReady ? "Preview only. Publication also requires a matching Keploy run. Enable Keploy in Admin Settings before a fresh operator run."
          : "Review the target, exact diff and digest before authorizing a draft."}</p>
        {incident && <ReviewEvidence incident={incident} />}
        <DiffViewer diff={incident?.repair?.diff} />

        <div className="control-bar" style={{ padding: 12 }}>
          <div className="field grow">
            <label htmlFor="approval-repo">Target GitHub Repo (owner/repo)</label>
            <input
              id="approval-repo"
              type="text"
              placeholder="Iamjustadityagupta/redwater-ai-oncall-automate"
              value={repo}
              onChange={(e) => onRepoChange(e.target.value)}
            />
          </div>
          <div className="actions">
            <button
              type="button"
              className="btn"
              disabled={!canAct || !recovered || !incident?.proof_integrity?.authenticated || !repo.trim() || working}
              onClick={() => void runAction(() => onPlanPr(repo.trim()))}
            >
              Generate Draft PR Plan
            </button>
            <button
              type="button"
              className="btn btn-primary"
              disabled={!canOpenPr}
              onClick={() => void runAction(() => onPublishPr(repo.trim(), prDigest, confirmExternalPr, confirmation))}
            >
              Approve &amp; Open Draft PR
            </button>
          </div>
          {prDigest && <div className="field grow">
            <label htmlFor="review-confirmation">Type the last 8 characters of the publication digest. Plans expire after 10 minutes.</label>
            <input id="review-confirmation" autoComplete="off" spellCheck={false} maxLength={8}
              value={confirmation} disabled={!eligible} onChange={e=>setConfirmation(e.target.value.trim().toLowerCase())} />
          </div>}
          <div className="check-row" style={{ width: "100%", paddingTop: 2, paddingBottom: 0 }}>
            <label>
              <input type="checkbox" disabled={!eligible} checked={confirmExternalPr} onChange={(e) => setConfirmExternalPr(e.target.checked)} />
              I reviewed this diff and authorize pushing a Draft PR to GitHub (never auto-merges)
            </label>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-head">
          <h2>Slack &amp; n8n Notification Dispatch</h2>
          <StatusBadge status={n8n?.status || "NOT_SENT"} />
        </div>
        {incident?.sponsor_receipts?.slack_preview?.text && (
          <div className="notice-warn" style={{ fontSize: 12 }}>
            <strong>Payload preview:</strong> {incident.sponsor_receipts.slack_preview.text}
          </div>
        )}
        <div className="control-bar" style={{ padding: 12 }}>
          <div className="check-row">
            <label>
              <input type="checkbox" checked={confirmExternalNotify} onChange={(e) => setConfirmExternalNotify(e.target.checked)} />
              Authorize sending terminal incident summary to configured n8n webhook
            </label>
          </div>
          <div className="actions">
            <button
              type="button"
              className="btn btn-primary"
              disabled={!canAct || !terminal || !confirmExternalNotify || working}
              onClick={() => void runAction(() => onNotify(confirmExternalNotify))}
            >
              Send Slack / n8n Summary
            </button>
          </div>
        </div>
        {actionMessage && <p className="mono" style={{ margin: 0, color: "#86efac" }}>{actionMessage}</p>}
      </div>
    </div>
  );
}
