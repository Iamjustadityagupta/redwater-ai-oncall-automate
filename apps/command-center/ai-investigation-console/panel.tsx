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
            {diag.mode==="local-retrieval" && <p className="muted">Live local diagnosis · TF-IDF similarity against six seeded incident patterns</p>}
            {incident?.model_reviews?.map(review=><div key={review.engine} className="kpi-card">
              <span className="kpi-label">{review.engine==="ollama"?"Ollama":"Docker Model Runner"} · Saved review</span>
              <p>{review.review}</p>
              <small>{review.model} · Advisory only. Check claims against the diff and tests. ·{" "}
                <a target="_blank" rel="noreferrer" href={"https://github.com/Iamjustadityagupta/redwater-ai-oncall-automate/actions/runs/"+review.run}>View CI run</a>
              </small>
            </div>)}
            {diag.evidence_quotes?.length ? (
              <div>
                <span className="kpi-label">Verbatim Evidence Quotes</span>
                <pre className="raw" style={{ marginTop: 6 }}>
                  {JSON.stringify(diag.evidence_quotes, null, 2)}
                </pre>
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
