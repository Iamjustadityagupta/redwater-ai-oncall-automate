"use client";

import type { MetricSummary } from "../app/types";
import { MetricComparisonSVG } from "../components/shared";

export default function View({ data }: { data: unknown }) {
  const m = (data || {}) as { baseline?: MetricSummary; failure?: MetricSummary; recovery?: MetricSummary; rollback?: MetricSummary };
  const cards = [
    { name: "Baseline (Known Good)", val: m.baseline },
    { name: "Failure Window", val: m.failure },
    { name: "Canary Candidate (20%)", val: m.recovery },
    { name: "Rollback Target", val: m.rollback },
  ];
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="card">
        <div className="card-head">
          <h2>Live Observability &amp; Latency Comparison</h2>
        </div>
        <div className="hero-banner" style={{ gridTemplateColumns: "repeat(4, minmax(140px, 1fr))" }}>
          {cards.map((c) => (
            <div className="kpi-card" key={c.name}>
              <span className="kpi-label">{c.name}</span>
              <div className="kpi-value">
                {typeof c.val?.error_rate === "number" ? `${(c.val.error_rate * 100).toFixed(1)}%` : "—"}
              </div>
              <span className="kpi-sub">
                {c.val?.requests ?? "—"} req · p95 {c.val?.p95_latency_ms ?? "—"} ms
              </span>
            </div>
          ))}
        </div>
        <MetricComparisonSVG baseline={m.baseline} failure={m.failure} recovery={m.recovery} />
      </div>
    </div>
  );
}
