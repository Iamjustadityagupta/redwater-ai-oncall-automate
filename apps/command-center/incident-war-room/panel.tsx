"use client";

import type { Incident, ScenarioInfo } from "../app/types";
import { DiffViewer, LiveErrorRateChartSVG } from "../components/shared";

export default function WarRoomPanel({
  incident,
  busy,
}: {
  incident: Incident | null;
  scenarios?: ScenarioInfo[];
  selectedScenarioId?: string;
  onSelectScenario?: (id: string) => void;
  busy?: boolean;
}) {
  const invalidProof = incident?.proof_integrity?.valid === false || incident?.proof_recomputed?.valid === false;
  const recoveryVerified =
    incident?.status === "RESOLVED" && incident.recovery_proof?.passed === true &&
    incident.proof_integrity?.valid === true && incident.proof_recomputed?.valid === true &&
    incident.proof_recomputed.decision === "PASS";
  const healthText = busy ? "Investigating"
    : incident?.status === "ESCALATED" ? "Escalated"
    : incident?.status === "INCONCLUSIVE" ? "Inconclusive"
    : invalidProof ? "Unverified"
    : incident?.status === "ROLLED_BACK" ? "Rolled back"
    : recoveryVerified ? "Recovered" : "Awaiting proof";
  const healthClass = busy ? "warn" : recoveryVerified ? "healthy"
    : incident?.status === "ESCALATED" ? "degraded" : "warn";

  const activeIncidents = incident?.service || "—";
  const p95Latency =
    typeof incident?.recovery?.p95_latency_ms === "number"
      ? `${incident.recovery.p95_latency_ms} ms`
      : typeof incident?.baseline?.p95_latency_ms === "number"
      ? `${incident.baseline.p95_latency_ms} ms`
      : "—";
  const recoveryRate = invalidProof ? "Unverified" : incident?.recovery_proof?.decision || "—";

  const stages = (incident?.timeline || []).map((event) => ({
    stage:event.stage.toLowerCase().replaceAll("_"," "),
    detail:event.detail,
    time:new Date(event.time).toLocaleTimeString(),
    state:"done",
  }));
  const causeSummary =
    incident?.diagnosis?.suspected_cause ||
    incident?.scenario_title ||
    "No recorded root cause available.";

  // Show compact diff in the Command Center card (strip file headers for clean ChatGPT-style look)
  const rawDiff = incident?.repair?.diff || "No recorded repair diff.";
  const compactDiff = rawDiff
    .split("\n")
    .filter((l) => !l.startsWith("---") && !l.startsWith("+++") && !l.startsWith("@@"))
    .join("\n");

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {/* Top 4 KPI Cards */}
      <section className="command-kpi-grid" aria-label="Run outcome metrics">
        <div className="kpi-card">
          <span className="kpi-label">Run outcome</span>
          <div className={`kpi-value ${healthClass}`}>{healthText}</div>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Service</span>
          <div className="kpi-value">{activeIncidents}</div>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">{incident?.recovery ? "Candidate p95" : "Baseline p95"}</span>
          <div className="kpi-value">{p95Latency}</div>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Recovery gate</span>
          <div className="kpi-value">{recoveryRate}</div>
        </div>
      </section>

      {/* Middle Row: Live error rate chart + Incident timeline */}
      <section className="command-mid-grid">
        <div className="card">
          <div className="card-head">
            <h2>Error rate by recorded stage</h2>
            <span className="muted" style={{ fontSize: 12 }}>
              {incident?.service || "Unknown"} service
            </span>
          </div>
          <LiveErrorRateChartSVG incident={incident} />
        </div>

        <div className="card">
          <div className="card-head">
            <h2>Incident timeline</h2>
          </div>
          <div className="timeline-stages">
            {stages.map((st,i) => (
              <div className="timeline-stage-row" key={i}>
                <div className="timeline-stage-left">
                  <span className={`stage-dot ${st.state}`} />
                  <span className="stage-name">{st.stage}<small className="stage-detail">{st.detail}</small></span>
                </div>
                {st.time && <span className="stage-time">{st.time}</span>}
              </div>
            ))}
          </div>
        </div>
      </section>

      
      <section className="card" aria-label="AI Investigation summary">
        <div className="card-head">
          <h2>Investigation · {incident?.id || "No incident"}</h2>
          <span className="muted mono" style={{ fontSize: 11.5 }}>
            {incident?.repair?.patch_provider || incident?.provider || "—"} · {incident?.elapsed_seconds != null ? `${incident.elapsed_seconds}s` : "—"}
          </span>
        </div>

        <p style={{ margin: 0, fontSize: 13.5, color: "#cfcfcf" }}>{causeSummary}</p>

        <DiffViewer diff={compactDiff} />

        <div className="verified-footer">
          {recoveryVerified ? (
            <span>{"✓ Local recovery verified"}</span>
          ) : busy ? (
            <span style={{ color: "#fbbf24" }}>● Verification in progress…</span>
          ) : (
            <span style={{ color: "#f87171" }}>{incident?.status || "STANDBY"} · Review recovery evidence</span>
          )}
        </div>
      </section>
    </div>
  );
}
