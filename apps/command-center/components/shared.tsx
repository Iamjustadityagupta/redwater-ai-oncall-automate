"use client";

import type { Incident, MetricSummary, RecoveryProof } from "../app/types";

export function StatusBadge({ status }: { status?: string | null }) {
  const s = (status || "STANDBY").toUpperCase();
  const cls =
    s === "RESOLVED" || s === "PASS" || s === "HEALTHY" || s === "DRAFT_PR_CREATED" || s === "CONTRACT_PASSED_REVIEW_ONLY"
      ? "badge ok"
      : s === "ROLLED_BACK" || s === "INCONCLUSIVE" || s === "RUNNING" || s === "INVESTIGATING" || s === "AWAITING_PUBLICATION_APPROVAL"
      ? "badge warn"
      : s === "ESCALATED" || s === "FAIL" || s === "DEGRADED" || s === "CONTRACT_FAILED"
      ? "badge err"
      : "badge info";
  return <span className={cls}>{s}</span>;
}

export function DiffViewer({ diff }: { diff?: string }) {
  if (!diff) {
    return <p className="muted">No patch diff generated yet.</p>;
  }
  const lines = diff.split("\n");
  return (
    <div className="diff-box" role="region" aria-label="Patch unified diff">
      {lines.map((line, i) => {
        const cls = line.startsWith("+") && !line.startsWith("+++")
          ? "diff-line diff-add"
          : line.startsWith("-") && !line.startsWith("---")
          ? "diff-line diff-del"
          : line.startsWith("@@")
          ? "diff-line diff-hunk"
          : "diff-line";
        return (
          <span key={i} className={cls}>
            {line || " "}
          </span>
        );
      })}
    </div>
  );
}

export function MetricComparisonSVG({
  baseline,
  failure,
  recovery,
}: {
  baseline?: MetricSummary;
  failure?: MetricSummary;
  recovery?: MetricSummary;
}) {
  const rows = [
    { label: "Baseline", m: baseline, color: "#38bdf8" },
    { label: "Failure", m: failure, color: "#ef4444" },
    { label: "Canary", m: recovery, color: "#22c55e" },
  ];
  const maxLat = Math.max(
    50,
    ...rows.map((r) => (typeof r.m?.p95_latency_ms === "number" ? r.m.p95_latency_ms : 0))
  );

  return (
    <svg viewBox="0 0 560 175" role="img" aria-label="Error rate and p95 latency across incident stages">
      <rect x="0" y="0" width="560" height="175" rx="8" fill="#070d19" />
      <text x="16" y="24" fill="#8fa5c2" fontSize="11" fontWeight="600">
        ERROR RATE &amp; P95 LATENCY BY STAGE
      </text>
      {rows.map((row, idx) => {
        const y = 46 + idx * 42;
        const errPct = typeof row.m?.error_rate === "number" ? row.m.error_rate * 100 : null;
        const p95 = typeof row.m?.p95_latency_ms === "number" ? row.m.p95_latency_ms : null;
        const barW = p95 != null ? Math.max(6, Math.round((p95 / maxLat) * 230)) : 0;
        return (
          <g key={row.label}>
            <text x="16" y={y + 14} fill="#eef4fc" fontSize="12" fontWeight="600">
              {row.label}
            </text>
            <rect x="92" y={y + 2} width="230" height="14" rx="4" fill="#111d32" />
            {barW > 0 && <rect x="92" y={y + 2} width={barW} height="14" rx="4" fill={row.color} />}
            <text x="334" y={y + 14} fill="#cbd5e1" fontSize="11.5">
              p95: {p95 != null ? `${p95} ms` : "—"} · err: {errPct != null ? `${errPct.toFixed(1)}%` : "—"}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

export function DependencyMapSVG({ incident }: { incident: Incident | null }) {
  const graph = incident?.investigation?.graph;
  if (graph?.nodes?.length) {
    const observations = graph.nodes.filter((n) => n.kind === "observation");
    const hypothesis = graph.nodes.find((n) => n.kind === "hypothesis");
    return (
      <svg viewBox="0 0 640 240" role="img" aria-label="Evidence links to hypothesis">
        <rect x="0" y="0" width="640" height="240" rx="10" fill="#070e1b" />
        {observations.slice(0, 3).map((n, i) => (
          <g key={n.id}>
            <rect x="14" y={20 + i * 72} width="270" height="52" rx="8" fill="#0f2138" stroke="rgba(86,204,242,0.38)" />
            <text x="26" y={42 + i * 72} fill="#56ccf2" fontSize="11" fontWeight="700">
              {n.id}
            </text>
            <text x="26" y={59 + i * 72} fill="#e2e8f0" fontSize="11.5">
              {n.label.slice(0, 38)}
            </text>
            {hypothesis && <line x1="284" y1={46 + i * 72} x2="365" y2="118" stroke="#56ccf2" strokeWidth="1.5" strokeDasharray="4 3" />}
          </g>
        ))}
        {hypothesis && (
          <g>
            <rect x="365" y="78" width="260" height="80" rx="10" fill="#171936" stroke="rgba(167,139,250,0.6)" />
            <text x="380" y="104" fill="#c4b5fd" fontSize="11" fontWeight="700">
              HYPOTHESIS (ADVISORY)
            </text>
            <text x="380" y="124" fill="#f8fafc" fontSize="12">
              {hypothesis.label.slice(0, 34)}
            </text>
            <text x="380" y="143" fill="#94a3b8" fontSize="11">
              Requires contract &amp; canary proof
            </text>
          </g>
        )}
      </svg>
    );
  }

  const svc = incident?.service || "target-service";
  const category = incident?.category || "awaiting-fault";
  const contractPass = incident?.after_tests?.passed;
  const canaryPass = incident?.recovery_proof?.decision === "PASS";
  const isBroken = incident?.status === "RUNNING" || incident?.status === "ESCALATED" || incident?.status === "ROLLED_BACK";

  return (
    <svg viewBox="0 0 640 220" role="img" aria-label="Service topology and verification path">
      <rect x="0" y="0" width="640" height="220" rx="10" fill="#070e1b" />
      <rect x="18" y="28" width="145" height="48" rx="8" fill="#0f2138" stroke="rgba(86,204,242,0.35)" />
      <text x="32" y="50" fill="#56ccf2" fontSize="11" fontWeight="700">ALERT SOURCE</text>
      <text x="32" y="66" fill="#e2e8f0" fontSize="12">2-Window Detector</text>

      <rect x="18" y="132" width="145" height="48" rx="8" fill="#0f2138" stroke="rgba(86,204,242,0.35)" />
      <text x="32" y="154" fill="#56ccf2" fontSize="11" fontWeight="700">EVIDENCE</text>
      <text x="32" y="170" fill="#e2e8f0" fontSize="12">Logs + Diff + Contract</text>

      <line x1="163" y1="52" x2="230" y2="104" stroke="#56ccf2" strokeWidth="1.5" />
      <line x1="163" y1="156" x2="230" y2="108" stroke="#56ccf2" strokeWidth="1.5" />

      <rect
        x="230"
        y="68"
        width="175"
        height="76"
        rx="10"
        fill={isBroken ? "rgba(239,68,68,0.14)" : "#102844"}
        stroke={isBroken ? "#ef4444" : "#56ccf2"}
        strokeWidth="1.5"
      />
      <text x="246" y="92" fill={isBroken ? "#fca5a5" : "#56ccf2"} fontSize="11" fontWeight="700">
        TARGET SERVICE
      </text>
      <text x="246" y="112" fill="#ffffff" fontSize="14" fontWeight="700">
        {svc}
      </text>
      <text x="246" y="131" fill="#94a3b8" fontSize="11">
        {category}
      </text>

      <line x1="405" y1="92" x2="462" y2="54" stroke={contractPass ? "#22c55e" : "#475569"} strokeWidth="1.5" />
      <line x1="405" y1="120" x2="462" y2="156" stroke={canaryPass ? "#22c55e" : "#475569"} strokeWidth="1.5" />

      <rect x="462" y="28" width="160" height="50" rx="8" fill="#0f2138" stroke={contractPass ? "#22c55e" : "rgba(86,204,242,0.3)"} />
      <text x="476" y="50" fill="#8fa5c2" fontSize="10.5" fontWeight="700">CONTRACT GATE</text>
      <text x="476" y="67" fill={contractPass ? "#86efac" : "#e2e8f0"} fontSize="12">
        {contractPass === true ? "PASS (0 errors)" : contractPass === false ? "BLOCKED" : "Pending"}
      </text>

      <rect x="462" y="132" width="160" height="50" rx="8" fill="#0f2138" stroke={canaryPass ? "#22c55e" : "rgba(86,204,242,0.3)"} />
      <text x="476" y="154" fill="#8fa5c2" fontSize="10.5" fontWeight="700">CANARY 20/80</text>
      <text x="476" y="171" fill={canaryPass ? "#86efac" : "#e2e8f0"} fontSize="12">
        {incident?.recovery_proof?.decision || "Pending"}
      </text>
    </svg>
  );
}

export function RecoveryGatesTable({ proof }: { proof?: RecoveryProof }) {
  if (!proof?.gates?.length) {
    return <p className="muted">Canary recovery gates have not run yet.</p>;
  }
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Gate</th>
            <th>State</th>
            <th>Observed</th>
            <th>Required</th>
          </tr>
        </thead>
        <tbody>
          {proof.gates.map((g) => (
            <tr key={g.name}>
              <td>{g.name}</td>
              <td>
                <StatusBadge status={g.state} />
              </td>
              <td className="mono">{String(g.observed ?? "—")}</td>
              <td className="mono">{String(g.required ?? "—")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
