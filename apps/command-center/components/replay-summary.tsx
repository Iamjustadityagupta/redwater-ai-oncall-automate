import type { Incident } from "../app/types";
import { StatusBadge } from "./shared";

export default function ReplaySummary({incident, expanded = false}: {incident: Incident; expanded?: boolean}) {
  const {replay, repair, diagnosis} = incident;
  const edit = repair?.derivation;
  const grade = diagnosis?.grade;
  if (!grade && !edit && !replay) return null;
  const valid = incident.proof_integrity?.valid !== false && incident.proof_recomputed?.valid !== false;
  const ready = replay?.passed && valid && (replay.requests ?? 0) > 0;
  const delta = replay?.before && replay.after;
  return <div className="trace-panel">
    <div className="trace-title">
      <strong>HTTP replay {replay?.requests ? " · " + replay.requests + " requests" : ""}</strong>
      <StatusBadge status={!replay ? "NOT RUN" : !valid ? "UNVERIFIED" : ready ? "PASS" : "FAIL"} />
    </div>
    {delta && <div className="trace-values">
      <div>Incorrect responses<b>{replay.before?.failed} → {replay.after?.failed}</b></div>
      <div>p95 latency<b>{replay.before?.p95_ms} → {replay.after?.p95_ms} ms</b></div>
      <div>Latency budget<b>{incident.latency_budget_ms} ms</b></div>
    </div>}
    {edit && <p><strong>{edit.rule.replaceAll("-", " ")}</strong> · app.py line {edit.start_line}{edit.end_line !== edit.start_line && "–" + edit.end_line}. {edit.reason}</p>}
    {grade && <p>Diagnosis · <strong>{grade.verdict}</strong> · predicted {grade.predicted?.replaceAll("_", " ") ?? "unknown"} · expected {grade.expected?.replaceAll("_", " ")}.</p>}
    {expanded && <div>
      <p>The original requests run in order on a fresh candidate before canary traffic. A separate rubric scores the diagnosis against the synthetic incident label.</p>
      {replay?.trace_sha256 && <p className="mono">Trace SHA-256 · {replay.trace_sha256}</p>}
      <p>Keploy · {incident.sponsor_receipts?.keploy?.status ?? "No receipt shown"}</p>
    </div>}
  </div>;
}
