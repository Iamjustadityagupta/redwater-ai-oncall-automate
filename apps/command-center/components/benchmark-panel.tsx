"use client";

import type { BenchmarkSummary } from "../app/types";
import { StatusBadge } from "./shared";

export default function BenchmarkPanel({
  benchmark,
  busy,
  canRun,
  onRunBenchmark,
  onRunScenario,
}: {
  benchmark: BenchmarkSummary | null;
  busy: boolean;
  canRun: boolean;
  onRunBenchmark: () => void;
  onRunScenario: (scenarioId: string) => void;
}) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="card">
        <div className="card-head">
          <div>
            <h2>Phase 4 Multi-Incident Benchmark</h2>
            <p className="muted" style={{ margin: "4px 0 0", fontSize: 12 }}>
              Runs all 6 seeded failure modes plus a post-deploy rollback drill and records measured diagnosis, test pass rate, and MTTR.
            </p>
          </div>
          <button className="btn btn-primary" disabled={!canRun || busy} onClick={onRunBenchmark}>
            {busy ? "Running…" : "Run Phase 4 Benchmark"}
          </button>
        </div>

        {!benchmark?.available && !benchmark?.runs?.length ? (
          <p className="muted">
            No benchmark file found yet (`runs/benchmark-latest.json`). Click <strong>Run Phase 4 Benchmark</strong> or run{" "}
            <span className="mono">python evaluation/run_hackathon_benchmark.py</span>.
          </p>
        ) : (
          <>
            <div className="hero-banner" style={{ gridTemplateColumns: "repeat(4, minmax(140px, 1fr))" }}>
              <div className="kpi-card">
                <span className="kpi-label">Diagnosed Correctly</span>
                <div className="kpi-value">
                  {benchmark.diagnosed_correctly}/{benchmark.total_incidents}
                </div>
                <span className="kpi-sub">{benchmark.diagnosis_accuracy_pct}% accuracy</span>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Fixed w/ Passing Tests</span>
                <div className="kpi-value">
                  {benchmark.fixed_with_passing_tests}/{benchmark.total_incidents}
                </div>
                <span className="kpi-sub">{benchmark.fix_pass_rate_pct}% pass rate</span>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Mean MTTR (Local)</span>
                <div className="kpi-value">{benchmark.mean_resolution_seconds}s</div>
                <span className="kpi-sub">
                  vs {benchmark.assumed_human_baseline_mean_seconds}s assumed human ({benchmark.speedup_vs_assumed_human_baseline}x)
                </span>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Rollback Safety Drill</span>
                <div className="kpi-value" style={{ fontSize: 18 }}>
                  <StatusBadge status={benchmark.rollback_safety_drill?.status} />
                </div>
                <span className="kpi-sub">{benchmark.rollback_safety_drill?.elapsed_seconds ?? "—"}s drill</span>
              </div>
            </div>

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Scenario</th>
                    <th>Category</th>
                    <th>Service</th>
                    <th>Status</th>
                    <th>Contract</th>
                    <th>Proof</th>
                    <th>Time (s)</th>
                    <th>Human Baseline</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {benchmark.runs?.map((row) => (
                    <tr key={row.scenario_id}>
                      <td className="mono">{row.scenario_id}</td>
                      <td>{row.category}</td>
                      <td>{row.service}</td>
                      <td>
                        <StatusBadge status={row.status} />
                      </td>
                      <td>
                        <StatusBadge status={row.contract_passed ? "PASS" : "FAIL"} />
                      </td>
                      <td>
                        <StatusBadge status={row.proof_valid ? "PASS" : "FAIL"} />
                      </td>
                      <td className="mono">{row.elapsed_seconds}s</td>
                      <td className="mono">{row.assumed_human_baseline_seconds}s</td>
                      <td>
                        <button className="btn" disabled={!canRun || busy} onClick={() => onRunScenario(row.scenario_id)}>
                          Replay
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {benchmark.note && <p className="muted" style={{ margin: 0, fontSize: 11.5 }}>{benchmark.note}</p>}
          </>
        )}
      </div>
    </div>
  );
}
