"use client";

import type { Incident } from "../app/types";
import { DiffViewer, StatusBadge } from "../components/shared";

export default function View({
  incident,
  readOnly = false,
  onOpenApprovals,
}: {
  incident: Incident | null;
  readOnly?: boolean;
  onOpenApprovals: () => void;
}) {
  const gh = incident?.sponsor_receipts?.github;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="card">
        <div className="card-head">
          <h2>Remediation &amp; Repair Viewer (Original vs Fixed)</h2>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <StatusBadge status={incident?.after_tests?.status || "STANDBY"} />
            {!readOnly && incident?.after_tests?.passed && (
              <button type="button" className="btn btn-primary" onClick={onOpenApprovals}>
                Review &amp; Open Draft PR →
              </button>
            )}
          </div>
        </div>
        <DiffViewer diff={incident?.repair?.diff} allowSplit />
        <div className="bento-2">
          <div className="kpi-card">
            <span className="kpi-label">Adapter &amp; Candidate Digest</span>
            <div className="mono" style={{ fontSize: 12, marginTop: 6, wordBreak: "break-all" }}>
              kind: {incident?.repair?.kind || "—"}
              <br />
              model_generated: {String(Boolean(incident?.repair?.model_generated))}
              <br />
              candidate: {incident?.repair?.candidate_sha256 || incident?.repair?.sha256 || "—"}
              <br />
              approval: {incident?.repair?.approval_sha256 || "—"}
            </div>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Contract &amp; GitHub Draft PR</span>
            <div className="mono" style={{ fontSize: 12, marginTop: 6 }}>
              runner: {incident?.after_tests?.runner || "—"}
              <br />
              github: {gh?.status || "NOT_CONFIGURED"}
              {gh?.url ? (
                <>
                  <br />
                  <a href={gh.url} target="_blank" rel="noreferrer">
                    {gh.url}
                  </a>
                </>
              ) : null}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
