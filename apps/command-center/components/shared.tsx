"use client";

import { useState } from "react";
import type { Incident, MetricSummary, RecoveryProof } from "../app/types";

export function StatusBadge({ status }: { status?: string | null }) {
  const s = (status || "STANDBY").toUpperCase();
  const cls =
    s === "RECOVERED" || s === "RESOLVED" || s === "PASS" || s === "HEALTHY" || s === "DRAFT_PR_CREATED" || s === "CONTRACT_PASSED_REVIEW_ONLY"
      ? "badge ok"
      : s === "ROLLED_BACK" || s === "ROLLED BACK" || s === "UNVERIFIED" || s === "INCONCLUSIVE" || s === "RUNNING" || s === "INVESTIGATING" || s === "AWAITING_PUBLICATION_APPROVAL"
      ? "badge warn"
      : s === "BLOCKED" || s === "ESCALATED" || s === "FAIL" || s === "DEGRADED" || s === "CONTRACT_FAILED"
      ? "badge err"
      : "badge info";
  return <span className={cls}>{s === "RECOVERED" ? "Recovered" : s}</span>;
}

export function DiffViewer({ diff, allowSplit = false }: { diff?: string; allowSplit?: boolean }) {
  const [mode, setMode] = useState<"unified" | "split">("unified");

  if (!diff) {
    return <p className="muted">No patch diff generated yet.</p>;
  }

  const lines = diff.split("\n");
  const originalLines: string[] = [];
  const fixedLines: string[] = [];
  for (const line of lines) {
    if (line.startsWith("---") || line.startsWith("+++") || line.startsWith("@@")) continue;
    if (line.startsWith("-")) {
      originalLines.push(line.slice(1));
    } else if (line.startsWith("+")) {
      fixedLines.push(line.slice(1));
    } else {
      const clean = line.startsWith(" ") ? line.slice(1) : line;
      originalLines.push(clean);
      fixedLines.push(clean);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      {allowSplit && (
        <div style={{ display: "flex", gap: 6, justifyContent: "flex-end" }}>
          <button
            type="button"
            className={`btn ${mode === "unified" ? "btn-primary" : ""}`}
            style={{ padding: "4px 10px", fontSize: 11.5 }}
            onClick={() => setMode("unified")}
          >
            Unified Diff
          </button>
          <button
            type="button"
            className={`btn ${mode === "split" ? "btn-primary" : ""}`}
            style={{ padding: "4px 10px", fontSize: 11.5 }}
            onClick={() => setMode("split")}
          >
            Original vs Fixed
          </button>
        </div>
      )}

      {mode === "unified" ? (
        <div className="diff-box" role="region" aria-label="Patch unified diff">
          {lines.map((line, i) => {
            const cls =
              line.startsWith("+") && !line.startsWith("+++")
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
      ) : (
        <div className="split-diff-grid" role="region" aria-label="Original vs Fixed code">
          <div>
            <div className="kpi-label" style={{ marginBottom: 4 }}>
              Original Code
            </div>
            <div className="diff-box">
              {originalLines.map((l, i) => (
                <span key={i} className="diff-line diff-del">
                  {l || " "}
                </span>
              ))}
            </div>
          </div>
          <div>
            <div className="kpi-label" style={{ marginBottom: 4 }}>
              Fixed Code
            </div>
            <div className="diff-box">
              {fixedLines.map((l, i) => (
                <span key={i} className="diff-line diff-add">
                  {l || " "}
                </span>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export function LiveErrorRateChartSVG({ incident }: { incident: Incident | null }) {
  const stages = [
    {label:"Baseline", sample:incident?.baseline},
    ...(incident?.alert_windows || []).map((sample,i)=>({label:"Alert "+(i+1), sample})),
    // The seeded run reuses its candidate samples for the recovery gate.
    {label:"Canary", sample:incident?.scenario_id && incident?.recovery ? undefined : incident?.canary?.candidate},
    {label:"Recovery", sample:incident?.recovery},
    {label:"Rollback", sample:incident?.rollback},
  ].flatMap(({label,sample})=>{
    const rate=sample?.error_rate;
    return typeof rate==="number" && Number.isFinite(rate) ? [{label,rate,sample}] : [];
  });
  if(stages.length<2) return <p className="muted">Waiting for two recorded request windows.</p>;
  const pts=stages.map((s,i)=>({...s,x:48+464*i/(stages.length-1),y:145-s.rate*110}));
  return <div>
    <svg viewBox="0 0 560 185" role="img" aria-label={pts.map(p=>p.label+" "+(p.rate*100).toFixed(1)+"%").join(", ")} style={{width:"100%"}}>
      {[35,90,145].map(y=><line key={y} x1="25" x2="535" y1={y} y2={y} stroke="#414345" strokeDasharray="3 4"/>)}
      <polyline fill="none" stroke="#87939e" strokeWidth="2" points={pts.map(p=>p.x+","+p.y).join(" ")}/>
      {pts.map(({x,y,rate,label,sample})=><g key={label} textAnchor="middle" fontSize="12">
        <title>{`${label} · ${sample?.requests} requests · ${sample?.server_errors} server errors`}</title>
        <circle cx={x} cy={y} r="5" fill={rate>0?"#fb977f":"#39dab0"}/>
        <text x={x} y={y-12} fill="#fafafa">{Number((100*rate).toFixed(1))}%</text>
        <text x={x} y="171" fill="#c0c6cc">{label}</text>
      </g>)}
    </svg>
    <div className="run-facts">{pts.map(({label,sample})=><span key={label}>{label} p95 <b>{sample?.p95_latency_ms==null?"—":sample.p95_latency_ms.toFixed(1)+" ms"}</b></span>)}</div>
  </div>;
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
    { label: "Baseline", m: baseline, color: "#93c5fd" },
    { label: "Failure", m: failure, color: "#f87171" },
    { label: "Canary", m: recovery, color: "#34d399" },
  ];
  const maxLat = Math.max(
    50,
    ...rows.map((r) => (typeof r.m?.p95_latency_ms === "number" ? r.m.p95_latency_ms : 0))
  );

  return (
    <svg viewBox="0 0 560 175" role="img" aria-label="Error rate and p95 latency across incident stages" style={{ width: "100%", height: "auto" }}>
      <rect x="0" y="0" width="560" height="175" rx="8" fill="#141414" />
      <text x="16" y="24" fill="#9b9b9b" fontSize="11" fontWeight="600">
        ERROR RATE &amp; P95 LATENCY BY STAGE
      </text>
      {rows.map((row, idx) => {
        const y = 46 + idx * 42;
        const errPct = typeof row.m?.error_rate === "number" ? row.m.error_rate * 100 : null;
        const p95 = typeof row.m?.p95_latency_ms === "number" ? row.m.p95_latency_ms : null;
        const barW = p95 != null ? Math.max(6, Math.round((p95 / maxLat) * 230)) : 0;
        return (
          <g key={row.label}>
            <text x="16" y={y + 14} fill="#ececec" fontSize="12" fontWeight="600">
              {row.label}
            </text>
            <rect x="92" y={y + 2} width="230" height="14" rx="4" fill="#232323" />
            {barW > 0 && <rect x="92" y={y + 2} width={barW} height="14" rx="4" fill={row.color} />}
            <text x="334" y={y + 14} fill="#cfcfcf" fontSize="11.5">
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
      <svg viewBox="0 0 640 240" role="img" aria-label="Evidence links to hypothesis" style={{ width: "100%", height: "auto" }}>
        <rect x="0" y="0" width="640" height="240" rx="10" fill="#141414" />
        {observations.slice(0, 3).map((n, i) => (
          <g key={n.id}>
            <rect x="14" y={20 + i * 72} width="270" height="52" rx="8" fill="#1f1f1f" stroke="#343434" />
            <text x="26" y={42 + i * 72} fill="#34d399" fontSize="11" fontWeight="700">
              {n.id}
            </text>
            <text x="26" y={59 + i * 72} fill="#ececec" fontSize="11.5">
              {n.label.slice(0, 38)}
            </text>
            {hypothesis && <line x1="284" y1={46 + i * 72} x2="365" y2="118" stroke="#34d399" strokeWidth="1.5" strokeDasharray="4 3" />}
          </g>
        ))}
        {hypothesis && (
          <g>
            <rect x="365" y="78" width="260" height="80" rx="10" fill="#1f1f1f" stroke="rgba(52,211,153,0.45)" />
            <text x="380" y="104" fill="#34d399" fontSize="11" fontWeight="700">
              HYPOTHESIS (ADVISORY)
            </text>
            <text x="380" y="124" fill="#f5f5f5" fontSize="12">
              {hypothesis.label.slice(0, 34)}
            </text>
            <text x="380" y="143" fill="#9b9b9b" fontSize="11">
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
    <svg viewBox="0 0 640 220" role="img" aria-label="Service topology and verification path" style={{ width: "100%", height: "auto" }}>
      <rect x="0" y="0" width="640" height="220" rx="10" fill="#141414" />
      <rect x="18" y="28" width="145" height="48" rx="8" fill="#1f1f1f" stroke="#333333" />
      <text x="32" y="50" fill="#34d399" fontSize="11" fontWeight="700">ALERT SOURCE</text>
      <text x="32" y="66" fill="#ececec" fontSize="12">2-Window Detector</text>

      <rect x="18" y="132" width="145" height="48" rx="8" fill="#1f1f1f" stroke="#333333" />
      <text x="32" y="154" fill="#34d399" fontSize="11" fontWeight="700">EVIDENCE</text>
      <text x="32" y="170" fill="#ececec" fontSize="12">Logs + Diff + Contract</text>

      <line x1="163" y1="52" x2="230" y2="104" stroke="#525252" strokeWidth="1.5" />
      <line x1="163" y1="156" x2="230" y2="108" stroke="#525252" strokeWidth="1.5" />

      <rect
        x="230"
        y="68"
        width="175"
        height="76"
        rx="10"
        fill={isBroken ? "rgba(248,113,113,0.12)" : "#1f1f1f"}
        stroke={isBroken ? "#f87171" : "#34d399"}
        strokeWidth="1.5"
      />
      <text x="246" y="92" fill={isBroken ? "#fca5a5" : "#34d399"} fontSize="11" fontWeight="700">
        TARGET SERVICE
      </text>
      <text x="246" y="112" fill="#ffffff" fontSize="14" fontWeight="700">
        {svc}
      </text>
      <text x="246" y="131" fill="#9b9b9b" fontSize="11">
        {category}
      </text>

      <line x1="405" y1="92" x2="462" y2="54" stroke={contractPass ? "#34d399" : "#525252"} strokeWidth="1.5" />
      <line x1="405" y1="120" x2="462" y2="156" stroke={canaryPass ? "#34d399" : "#525252"} strokeWidth="1.5" />

      <rect x="462" y="28" width="160" height="50" rx="8" fill="#1f1f1f" stroke={contractPass ? "#34d399" : "#333333"} />
      <text x="476" y="50" fill="#9b9b9b" fontSize="10.5" fontWeight="700">CONTRACT GATE</text>
      <text x="476" y="67" fill={contractPass ? "#34d399" : "#ececec"} fontSize="12">
        {contractPass === true ? "PASS (0 errors)" : contractPass === false ? "BLOCKED" : "Pending"}
      </text>

      <rect x="462" y="132" width="160" height="50" rx="8" fill="#1f1f1f" stroke={canaryPass ? "#34d399" : "#333333"} />
      <text x="476" y="154" fill="#9b9b9b" fontSize="10.5" fontWeight="700">CANARY 20/80</text>
      <text x="476" y="171" fill={canaryPass ? "#34d399" : "#ececec"} fontSize="12">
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
