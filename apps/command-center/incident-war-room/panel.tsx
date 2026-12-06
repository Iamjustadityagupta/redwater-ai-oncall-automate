"use client";

import type { Incident, ScenarioInfo } from "../app/types";
import { DiffViewer, LiveErrorRateChartSVG } from "../components/shared";

const DEFAULT_STAGES = ["Detected", "Investigated", "Patch generated", "Verified", "Recovered"];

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
  const isDegraded = incident?.status === "ESCALATED" || incident?.status === "ROLLED_BACK";

  const healthText = busy ? "Investigating" : !incident ? "Unknown" : isDegraded ? "Degraded" : incident.status === "RESOLVED" ? "Recovered" : "Unknown";
  const healthClass = busy ? "warn" : isDegraded ? "degraded" : "healthy";

  const activeIncidents = busy || isDegraded ? "01" : "00";
  const p95Latency =
    typeof incident?.recovery?.p95_latency_ms === "number"
      ? `${incident.recovery.p95_latency_ms} ms`
      : typeof incident?.baseline?.p95_latency_ms === "number"
      ? `${incident.baseline.p95_latency_ms} ms`
      : "—";
  const recoveryRate = incident?.recovery_proof?.passed === true ? "PASS" : incident?.recovery_proof?.passed === false ? "FAIL" : "—";

  const timelineMap = new Map((incident?.timeline || []).map((t) => [t.stage.toLowerCase(), t]));
  const stages = DEFAULT_STAGES.map((stage, idx) => {
    const match = timelineMap.get(stage.toLowerCase());
    const completed = Boolean(match);
    const active = busy && !match && idx === (incident?.timeline?.length || 0);
    return {
      stage,
      time: match?.time || "",
      state: completed ? "done" : active ? "active" : "",
    };
  });

  const causeSummary =
    incident?.scenario_title ||
    incident?.diagnosis?.suspected_cause ||
    "No recorded root cause available.";

  // Show compact diff in the Command Center card (strip file headers for clean ChatGPT-style look)
  const rawDiff = incident?.repair?.diff || "No recorded repair diff.";
  const compactDiff = rawDiff
    .split("\n")
    .filter((l) => !l.startsWith("---") && !l.startsWith("+++") && !l.startsWith("@@"))
    .join("\n");

  const recoveryVerified =
    incident?.status === "RESOLVED" && incident?.recovery_proof?.passed === true && incident?.proof_integrity?.valid === true;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {/* Top 4 KPI Cards */}
      <section className="command-kpi-grid" aria-label="System health metrics">
        <div className="kpi-card">
          <span className="kpi-label">System health</span>
          <div className={`kpi-value ${healthClass}`}>{healthText}</div>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Active incidents</span>
          <div className="kpi-value">{activeIncidents}</div>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">P95 latency</span>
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
            {stages.map((st) => (
              <div className="timeline-stage-row" key={st.stage}>
                <div className="timeline-stage-left">
                  <span className={`stage-dot ${st.state}`} />
                  <span className="stage-name">{st.stage}</span>
                </div>
                {st.time && <span className="stage-time">{st.time}</span>}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Bottom Card: AI Investigation — INC-001 */}
      <section className="card" aria-label="AI Investigation summary">
        <div className="card-head">
          <h2>AI Investigation — {incident?.id || "No incident"}</h2>
          <span className="muted mono" style={{ fontSize: 11.5 }}>
            {incident?.provider || "—"} · {incident?.elapsed_seconds != null ? `${incident.elapsed_seconds}s` : "—"}
          </span>
        </div>

        <p style={{ margin: 0, fontSize: 13.5, color: "#cfcfcf" }}>{causeSummary}</p>

        <DiffViewer diff={compactDiff} />

        <div className="verified-footer">
          {recoveryVerified ? (
            <span>{incident?.mode === "demo" ? "Simulated recovery" : "✓ Recovery verified"}</span>
          ) : busy ? (
            <span style={{ color: "#fbbf24" }}>● Verification in progress…</span>
          ) : (
            <span style={{ color: "#f87171" }}>✕ Blocked by safety gate ({incident?.status || "STANDBY"})</span>
          )}
        </div>
      </section>
    </div>
  );
}
