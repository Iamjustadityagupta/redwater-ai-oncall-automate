"use client";

import type { Incident, MetricSummary } from "../app/types";
import { LiveErrorRateChartSVG, MetricComparisonSVG } from "../components/shared";

export default function View({ data, incident }: { data: unknown; incident?: Incident | null }) {
  const m = (data || {}) as {
    baseline?: MetricSummary;
    failure?: MetricSummary;
    recovery?: MetricSummary;
    rollback?: MetricSummary;
  };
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
          <h2>Live Observability — Health, Errors &amp; Latency</h2>
        </div>
        <div className="command-kpi-grid">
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
      </div>

      <div className="bento-2">
        <div className="card">
          <div className="card-head">
            <h2>Live Error Rate</h2>
          </div>
          <LiveErrorRateChartSVG incident={incident || null} />
        </div>
        <div className="card">
          <div className="card-head">
            <h2>Stage Latency &amp; Error Comparison</h2>
          </div>
          <MetricComparisonSVG baseline={m.baseline} failure={m.failure} recovery={m.recovery} />
        </div>
      </div>
    </div>
  );
}
