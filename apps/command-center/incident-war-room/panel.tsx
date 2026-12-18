"use client";

import { useEffect, useState } from "react";
import type { Incident, ScenarioInfo } from "../app/types";
import ReplaySummary from "../components/replay-summary";
import { outcome, recoveryVerified } from "../components/outcome";
import { DiffViewer, LiveErrorRateChartSVG } from "../components/shared";

export default function WarRoomPanel({
  incident,
  busy,
  retryLocal,
}: {
  incident: Incident | null;
  scenarios?: ScenarioInfo[];
  selectedScenarioId?: string;
  onSelectScenario?: (id: string) => void;
  busy?: boolean;
  retryLocal?: ()=>void;
}) {
  const [localTime, setLocalTime] = useState(false);
  useEffect(() => setLocalTime(true), []);
  const isDegraded = incident?.status === "ESCALATED" || incident?.status === "ROLLED_BACK";

  const invalidProof = incident?.proof_integrity?.valid === false || incident?.proof_recomputed?.valid === false;
  const stopped = incident?.status === "ESCALATED" && !incident.recovery_proof;
  const earlyExit = stopped && incident?.proof_integrity?.valid !== false;
  const healthText = outcome(incident, busy);
  const verified = !busy && recoveryVerified(incident);
  const healthClass = verified ? "healthy" : isDegraded && !busy ? "degraded" : "warn";
  const usesLocalRepair = incident?.repair?.patch_provider === "source-rewrite";
  const source = usesLocalRepair ? "Source rewrite" : incident?.repair?.patch_provider;
  const samples = incident?.recovery;
  const activeIncidents = incident?.service || "—";
  const p95Latency =
    typeof incident?.recovery?.p95_latency_ms === "number"
      ? `${incident.recovery.p95_latency_ms} ms`
      : typeof incident?.baseline?.p95_latency_ms === "number"
      ? `${incident.baseline.p95_latency_ms} ms`
      : "—";
  const recoveryRate = earlyExit ? "Not run" : invalidProof || healthText === "Unverified" ? "Unverified" : incident?.recovery_proof?.decision || "—";

  const stages = (incident?.timeline || []).map((event) => ({
    stage: event.stage === "RESOLVED" ? (verified ? "Recovered" : "Canary passed")
      : event.stage === "ESCALATED" ? "Repair blocked"
      : event.stage.toLowerCase().replaceAll("_"," "),
    detail: event.detail,
    time:localTime ? new Date(event.time).toLocaleTimeString() : new Date(event.time).toISOString().slice(11,19) + " UTC",
    state:event.stage.toUpperCase()==="ESCALATED" ? "failed" : "done",
  }));
  const causeSummary =
    incident?.diagnosis?.suspected_cause ||
    incident?.scenario_title ||
    "No recorded root cause available.";

  // Keep just the changed lines and their context.
  const rawDiff = incident?.repair?.diff || (busy ? "Preparing the repair…" : "No recorded repair diff.");
  const compactDiff = rawDiff
    .split("\n")
    .filter((l) => !l.startsWith("---") && !l.startsWith("+++") && !l.startsWith("@@"))
    .join("\n");

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {stopped && <div className="notice-err" role="alert">
        <strong>{incident?.repair ? "Repair stopped before recovery" : "No patch recorded"} · Recovery was not tested</strong>
        {incident?.diagnosis?.ai_reason && <div>Diagnosis — {incident.diagnosis.ai_reason}</div>}
        <div>{incident?.error || incident?.timeline?.find(e=>e.stage==="ESCALATED")?.detail || "Review the incident log."}</div>
        {retryLocal && <>
          <p>Start a separate run with a bounded source rewrite and the same verification settings. The original record stays in history.</p>
          <button className="btn" onClick={retryLocal}>Retry with a source rewrite</button>
        </>}
      </div>}
      <section className="command-kpi-grid" aria-label="Run outcome metrics">
        <div className="kpi-card">
          <span className="kpi-label">Run outcome</span>
          <div role="status" className={`kpi-value ${healthClass}`}>{healthText}</div>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Service</span>
          <div className="kpi-value">{activeIncidents}</div>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">{incident?.recovery ? "Recovery" : "Baseline"} p95 latency</span>
          <div className="kpi-value">{p95Latency}</div>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Recovery gate</span>
          <div className={verified ? "kpi-value healthy" : "kpi-value"}>{recoveryRate}</div>
        </div>
      </section>

      {verified && samples && (
        <div className="recovery-summary">
          <strong>✓ Contract passed</strong>
          <span>{samples.correct_responses} of {samples.requests} correct responses</span>
          <span>{samples.server_errors} server errors</span>
          <span>Proof verified</span>
          <span>{source}</span>
        </div>
      )}
      {busy && incident?.timeline?.at(-1)?.stage==="DOCKER_VERIFYING" && <p className="muted" role="status">
        Running baseline and repair tests in Docker. The worker can take a minute to start.
      </p>}
      {incident?.after_tests?.runner==="hosted_docker_container" && <p className="muted">
        Live Docker verification · {incident.after_tests.passed ? "Baseline failed, repair passed" : "Contract failed"} · Job {incident.after_tests.execution_id?.slice(0,12)}
      </p>}
      {incident?.docker_receipt && <p className="muted">Matched Docker CI contract · Fresh local checks in Recovery Proof</p>}
      {(incident?.provider_switch || incident?.fallback_reason || incident?.diagnosis?.ai_reason) && (
        <details className="provider-details">
          <summary>
            {incident.fallback_reason ? "Local repair used" : incident.provider_switch ? "Model switched" : "Local diagnosis used"}
            {" · "}{incident.provider} requested
          </summary>
          {incident.provider_switch && <p>{incident.provider_switch.from} → {incident.provider_switch.to} during {incident.provider_switch.step} · {incident.provider_switch.reason}</p>}
          {incident.diagnosis?.ai_reason && <p>{incident.diagnosis.ai_reason}</p>}
          {incident.fallback_reason && incident.fallback_reason !== incident.diagnosis?.ai_reason && <p>{incident.fallback_reason}</p>}
          {incident.fallback_reason && <p>AEGIS used a bounded source rewrite. This run earns no model patch credit.</p>}
        </details>
      )}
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
              <div className="timeline-stage-row" key={i} title={st.detail}>
                <div className="timeline-stage-left">
                  <span className={`stage-dot ${st.state}`} style={st.state==="failed"?{background:"#f87171",boxShadow:"none"}:undefined} />
                  <span className="stage-name">{st.stage}</span>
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
            {source || (busy ? "Preparing patch" : "No patch recorded")} · {incident?.elapsed_seconds != null ? `${incident.elapsed_seconds}s` : "—"}
          </span>
        </div>

        <p style={{ margin: 0, fontSize: 13.5, color: "#cfcfcf" }}>{causeSummary}</p>

        <div className="run-facts">
          <span>Requested <b>{incident?.provider || "—"}</b></span>
          <span>Diagnosis <b>{incident?.diagnosis?.ai_error ? "Unavailable" : incident?.diagnosis?.mode === "request-analysis" ? "HTTP observations" : incident?.diagnosis?.ai_review?.selected_provider || (incident?.diagnosis ? "Model hypothesis" : "Pending")}</b></span>
          <span>Patch <b>{incident?.repair?.patch_provider || "—"}</b></span>
          <span>Contract <b>{incident?.after_tests?.passed === true ? "Passed" : incident?.after_tests ? "Blocked" : stopped ? "Not run" : "Pending"}</b></span>
        </div>
        {incident && <ReplaySummary incident={incident} />}
        <DiffViewer diff={compactDiff} />

        <div className="verified-footer">
          {verified ? (
            <span>{"✓ Recovered · Local recovery verified"}</span>
          ) : busy ? (
            <span style={{ color: "#fbbf24" }}>● Verification in progress…</span>
          ) : (
            <span style={{ color: "#f87171" }}>{healthText} · Review recovery evidence</span>
          )}
        </div>
      </section>
    </div>
  );
}
