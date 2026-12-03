"use client";

import type { Incident, ScenarioInfo } from "../app/types";
import { DependencyMapSVG, DiffViewer, MetricComparisonSVG, RecoveryGatesTable, StatusBadge } from "../components/shared";

export default function WarRoomPanel({
  incident,
  scenarios,
  selectedScenarioId,
  onSelectScenario,
}: {
  incident: Incident | null;
  scenarios: ScenarioInfo[];
  selectedScenarioId: string;
  onSelectScenario: (id: string) => void;
}) {
  const errPct =
    typeof incident?.alert_windows?.[1]?.error_rate === "number"
      ? `${(incident.alert_windows[1].error_rate * 100).toFixed(1)}%`
      : typeof incident?.alert_windows?.[0]?.error_rate === "number"
      ? `${(incident.alert_windows[0].error_rate * 100).toFixed(1)}%`
      : "—";

  const recoveryErr =
    typeof incident?.recovery?.error_rate === "number"
      ? `${(incident.recovery.error_rate * 100).toFixed(1)}%`
      : "—";

  const cause =
    incident?.diagnosis?.suspected_cause ||
    (typeof incident?.investigation?.diagnosis === "object" &&
      incident?.investigation?.diagnosis !== null &&
      "suspected_cause" in incident.investigation.diagnosis
      ? String((incident.investigation.diagnosis as { suspected_cause?: string }).suspected_cause || "")
      : "") ||
    "Trigger a seeded fault to start root-cause diagnosis.";

  const olostepRefs = incident?.sponsor_receipts?.olostep?.references || [];
  const timeline = incident?.timeline || [];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {/* Row 1: Incident Overview | Root-Cause Map | AI Diagnosis */}
      <div className="bento-3">
        <div className="card">
          <div className="card-head">
            <h2>Incident Overview</h2>
            <StatusBadge status={incident?.status || "STANDBY"} />
          </div>
          <div>
            <strong style={{ fontSize: 15 }}>{incident?.scenario_title || "No active incident"}</strong>
            <p className="muted" style={{ margin: "4px 0 0", fontSize: 12 }}>
              {incident ? `ID ${incident.id} · Service ${incident.service || "checkout"} · Mode ${incident.provider || incident.mode || "offline"}` : "Select any seeded failure mode above and click Break Production & Run."}
            </p>
          </div>
          <div className="bento-2" style={{ gap: 8 }}>
            <div className="kpi-card" style={{ padding: 10 }}>
              <span className="kpi-label">Incident Error Rate</span>
              <div className="kpi-value" style={{ fontSize: 20, color: "#fca5a5" }}>{errPct}</div>
              <span className="kpi-sub">p95 {incident?.alert_windows?.[1]?.p95_latency_ms ?? "—"} ms</span>
            </div>
            <div className="kpi-card" style={{ padding: 10 }}>
              <span className="kpi-label">Canary Error Rate</span>
              <div className="kpi-value" style={{ fontSize: 20, color: "#86efac" }}>{recoveryErr}</div>
              <span className="kpi-sub">p95 {incident?.recovery?.p95_latency_ms ?? "—"} ms</span>
            </div>
          </div>
        </div>

        <div className="card">
          <div className="card-head">
            <h2>Root-Cause Dependency Map</h2>
            <StatusBadge status={incident?.after_tests?.passed ? "CONTRACT_PASSED_REVIEW_ONLY" : incident?.status} />
          </div>
          <DependencyMapSVG incident={incident} />
        </div>

        <div className="card">
          <div className="card-head">
            <h2>AI Diagnosis &amp; Knowledge</h2>
            <StatusBadge status={incident?.diagnosis ? "DIAGNOSED" : "STANDBY"} />
          </div>
          <p style={{ margin: 0, fontSize: 13 }}>{cause}</p>
          {incident?.diagnosis?.evidence_ids?.length ? (
            <div className="check-row">
              {incident.diagnosis.evidence_ids.map((id) => (
                <span key={id} className="badge info">
                  {id}
                </span>
              ))}
            </div>
          ) : null}
          {olostepRefs.length > 0 && (
            <div style={{ fontSize: 12 }}>
              <span className="muted">Olostep references:</span>
              <ul style={{ margin: "4px 0 0", paddingLeft: 16 }}>
                {olostepRefs.slice(0, 3).map((r, i) => (
                  <li key={i}>
                    <a href={r.url} target="_blank" rel="noreferrer">
                      {r.title || r.url}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {incident?.sponsor_receipts?.slack_preview?.text && (
            <div className="notice-warn" style={{ fontSize: 11.5, padding: "8px 10px" }}>
              <strong>Slack preview:</strong> {incident.sponsor_receipts.slack_preview.text}
            </div>
          )}
        </div>
      </div>

      {/* Row 2: Seeded Service Catalog | Live Investigation Timeline | Patch Diff & Approval */}
      <div className="bento-3">
        <div className="card">
          <div className="card-head">
            <h2>Target Services (6 Seeded)</h2>
            <span className="badge info">{scenarios.length} scenarios</span>
          </div>
          <div className="service-grid">
            {(scenarios.length
              ? scenarios
              : [
                  { id: "null-pointer-deploy", service: "checkout", category: "null-pointer", title: "", issue: "" },
                  { id: "wrong-env-config", service: "pricing", category: "wrong-env-var", title: "", issue: "" },
                  { id: "slow-query-regression", service: "catalog", category: "slow-query", title: "", issue: "" },
                  { id: "division-zero-crash", service: "billing", category: "division-by-zero", title: "", issue: "" },
                  { id: "bad-dependency-schema", service: "orders", category: "dependency-bump", title: "", issue: "" },
                  { id: "memory-cache-leak", service: "session-cache", category: "memory-leak", title: "", issue: "" },
                ]
            ).map((sc) => {
              const active = incident?.scenario_id === sc.id || selectedScenarioId === sc.id;
              const degraded = incident?.scenario_id === sc.id && ["RUNNING", "ESCALATED", "ROLLED_BACK"].includes(incident.status);
              return (
                <button
                  key={sc.id}
                  type="button"
                  onClick={() => onSelectScenario(sc.id)}
                  className={`service-pill ${degraded ? "degraded" : active ? "active" : ""}`}
                  style={{ textAlign: "left", cursor: "pointer", color: "inherit" }}
                >
                  <strong style={{ fontSize: 12.5 }}>{sc.service}</strong>
                  <span className="muted" style={{ fontSize: 11 }}>{sc.category}</span>
                </button>
              );
            })}
          </div>
          <MetricComparisonSVG baseline={incident?.baseline} failure={incident?.alert_windows?.[1]} recovery={incident?.recovery} />
        </div>

        <div className="card">
          <div className="card-head">
            <h2>Investigation Timeline</h2>
            <span className="mono muted">{incident?.elapsed_seconds != null ? `${incident.elapsed_seconds}s` : "—"}</span>
          </div>
          {timeline.length === 0 ? (
            <p className="muted">Waiting for incident execution.</p>
          ) : (
            <ol className="timeline">
              {timeline.map((ev, idx) => (
                <li key={idx}>
                  <span className="tl-time">{ev.time?.slice(11, 19) || ""}</span>
                  <span className="tl-stage">{ev.stage}</span>
                  <span>{ev.detail}</span>
                </li>
              ))}
            </ol>
          )}
        </div>

        <div className="card">
          <div className="card-head">
            <h2>Patch Diff &amp; Safety Gates</h2>
            <StatusBadge status={incident?.after_tests?.status} />
          </div>
          <DiffViewer diff={incident?.repair?.diff} />
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
            <span className="badge info">Keploy: {incident?.sponsor_receipts?.keploy?.status || "NOT_RUN"}</span>
            <span className="badge info">GitHub: {incident?.sponsor_receipts?.github?.status || "NOT_RUN"}</span>
            <span className="badge info">n8n: {incident?.sponsor_receipts?.n8n?.status || "NOT_RUN"}</span>
          </div>
          {incident?.repair?.approval_sha256 && (
            <div className="mono muted" style={{ fontSize: 11, wordBreak: "break-all" }}>
              Approval SHA-256: {incident.repair.approval_sha256}
            </div>
          )}
        </div>
      </div>

      {/* Row 3: Recovery Gates */}
      <div className="card">
        <div className="card-head">
          <h2>Recovery Verification Gates (20% Candidate / 80% Reference)</h2>
          <StatusBadge status={incident?.recovery_proof?.decision} />
        </div>
        <RecoveryGatesTable proof={incident?.recovery_proof} />
      </div>
    </div>
  );
}
