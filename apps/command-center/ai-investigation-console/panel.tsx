"use client";

import type { Incident } from "../app/types";
import { StatusBadge } from "../components/shared";

export default function View({ incident }: { incident: Incident | null }) {
  const diag = incident?.diagnosis;
  const olostep = incident?.sponsor_receipts?.olostep;
  const attempts = diag?.ai_review?.attempts || [];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="card">
        <div className="card-head">
          <h2>AI Investigation Console</h2>
          <StatusBadge status={diag ? "DIAGNOSED" : "STANDBY"} />
        </div>
        {!diag ? (
          <p className="muted">No AI investigation output yet.</p>
        ) : (
          <>
            <div className="source-strip" role="status">
              <span>Diagnosis <strong>{diag.ai_review?.selected_provider || diag.mode || "Scenario fallback"}</strong></span>
              <span>Patch <strong>{incident?.repair?.patch_provider || "Pending"}</strong></span>
              <span>{diag.assessment || "Review against the evidence"}</span>
            </div>
            {diag.observations?.length ? <section className="obs"><h3>Measured symptoms</h3>
              {diag.observations.map(line=><p key={line}>{line}</p>)}</section> : null}
            <div className="bento-2">
              <div className="kpi-card">
                <span className="kpi-label">Suspected Root Cause</span>
                <p style={{ margin: "6px 0 0" }}>{diag.suspected_cause || "—"}</p>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Proposed Fix &amp; Next Check</span>
                <p style={{ margin: "6px 0 0" }}>{diag.proposed_fix || "—"}</p>
                <p className="muted" style={{ margin: "4px 0 0", fontSize: 12 }}>
                  Next check: {diag.next_check || "—"}
                </p>
              </div>
            </div>
            {diag.evidence_quotes?.length ? (
              <div>
                <span className="kpi-label">Verbatim Evidence Quotes</span>
                {diag.evidence_quotes.map((q,i)=>{
                  const source=diag.citation_sources?.find(s=>s.id===q.id);
                  return <blockquote className="citation" key={i}>
                    <strong>{q.id} · {source?.path || "Cited record"}</strong>
                    <p>{q.quote}</p>
                    {source?.sha256 && <small>SHA-256 {source.sha256}</small>}
                  </blockquote>;
                })}
              </div>
            ) : null}
            {attempts.length > 0 && (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Provider</th>
                      <th>Status</th>
                      <th>Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {attempts.map((a, i) => (
                      <tr key={i}>
                        <td className="mono">{a.provider}</td>
                        <td><StatusBadge status={a.status} /></td>
                        <td>{a.reason || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </div>

      <div className="card">
        <div className="card-head">
          <h2>Olostep External Knowledge References</h2>
          <StatusBadge status={olostep?.status || "NOT_RUN"} />
        </div>
        {olostep?.references?.length ? (
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            {olostep.references.map((ref, i) => (
              <li key={i} style={{ marginBottom: 8 }}>
                <a href={ref.url} target="_blank" rel="noreferrer">
                  {ref.title || ref.url}
                </a>
                {ref.description && <p className="muted" style={{ margin: "2px 0 0", fontSize: 12 }}>{ref.description}</p>}
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">No external public references queried for this run.</p>
        )}
      </div>
    </div>
  );
}
