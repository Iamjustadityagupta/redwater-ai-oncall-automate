import type { Incident } from "../app/types";

export default function ReviewEvidence({ incident }: { incident: Incident }) {
  const replay = incident.replay;
  const stages = [
    ["Before repair", replay?.before?.p95_ms, replay?.before?.failed, replay?.requests],
    ["HTTP replay", replay?.after?.p95_ms, replay?.after?.failed, replay?.requests],
    ["Candidate", incident.canary?.candidate?.p95_latency_ms, incident.canary?.candidate?.failed_assertions, incident.canary?.candidate?.requests],
    ["Reference", incident.canary?.reference?.p95_latency_ms, incident.canary?.reference?.failed_assertions, incident.canary?.reference?.requests],
  ] as const;
  const max = Math.max(1, ...stages.map(([,ms]) => ms ?? 0));
  const budget = incident.latency_budget_ms;
  return <section className="review-chart" aria-label="Replay and canary evidence">
    <header><strong>p95 latency</strong><span>Budget {budget ?? "—"} ms</span></header>
    {stages.map(([label,ms,errors,count]) =>
      <div className="review-stage" key={label}>
        <span>{label}</span>
        <div aria-hidden="true"><i className={ms != null && budget != null && ms > budget ? "late" : ""}
          style={{width: ms != null ? Math.max(1, 100*ms/max)+"%" : "0%"}} /></div>
        <code>{ms != null ? ms.toFixed(2)+" ms" : "—"}</code>
        <span>{errors == null || count == null ? "No samples" : errors+" / "+count+" incorrect"}</span>
      </div>)}
    <footer>
      <span>{incident.proof_integrity?.authenticated ? "HMAC verified" : "Unsigned or unverified"}</span>
      <code>{incident.proof_integrity?.key_id}</code>
    </footer>
  </section>;
}
