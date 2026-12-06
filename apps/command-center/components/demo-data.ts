import type { BenchmarkSummary, Incident, ScenarioInfo } from "../app/types";

export const DEMO_SCENARIOS: ScenarioInfo[] = [
  {
    id: "null-pointer-deploy",
    title: "Division-by-zero / missing count guard in checkout service",
    category: "zero-division",
    service: "checkout",
    severity: "SEV-1",
    issue: "ZeroDivisionError when count is 0 on empty cart summary",
    assumed_human_baseline_seconds: 900,
    latency_budget_ms: 120,
  },
  {
    id: "wrong-env-config",
    title: "Unparsed env var string in pricing tax calculation",
    category: "wrong-env-var",
    service: "pricing",
    severity: "SEV-2",
    issue: "TypeError: can't multiply sequence by non-int of type 'float'",
    assumed_human_baseline_seconds: 720,
    latency_budget_ms: 100,
  },
  {
    id: "slow-query-regression",
    title: "N+1 unindexed lookup latency regression in catalog",
    category: "slow-query",
    service: "catalog",
    severity: "SEV-2",
    issue: "P95 latency exceeded 450ms SLO budget after unindexed join",
    assumed_human_baseline_seconds: 1200,
    latency_budget_ms: 150,
  },
  {
    id: "division-zero-crash",
    title: "ZeroDivisionError on empty order summary batch",
    category: "division-by-zero",
    service: "billing",
    severity: "SEV-1",
    issue: "Batch settlement crashes when invoice count is zero",
    assumed_human_baseline_seconds: 600,
    latency_budget_ms: 120,
  },
  {
    id: "bad-dependency-schema",
    title: "Upstream SDK bump sends structured amount object",
    category: "dependency-bump",
    service: "orders",
    severity: "SEV-1",
    issue: "AttributeError: 'dict' object has no attribute 'real'",
    assumed_human_baseline_seconds: 1080,
    latency_budget_ms: 120,
  },
  {
    id: "memory-cache-leak",
    title: "Unbounded session cache growth causes memory limit failure",
    category: "memory-leak",
    service: "session-cache",
    severity: "SEV-1",
    issue: "Unbounded dictionary retention triggers OOM worker restarts",
    assumed_human_baseline_seconds: 1500,
    latency_budget_ms: 140,
  },
];

export const DEMO_INCIDENT_001: Incident = {
  id: "INC-001",
  scenario_id: "null-pointer-deploy",
  scenario_title: "Root cause identified in checkout service.",
  category: "division-by-zero",
  service: "checkout",
  status: "RESOLVED",
  started_at: "2026-12-06T18:40:00Z",
  finished_at: "2026-12-06T18:40:11Z",
  elapsed_seconds: 10.86,
  assumed_human_baseline_seconds: 900,
  provider: "offline",
  mode: "demo",
  timeline: [
    { time: "18:40:00", stage: "Detected", detail: "2-window detector flagged 500 error spike in checkout" },
    { time: "18:40:03", stage: "Investigated", detail: "AI grounded ZeroDivisionError in checkout/summary.py" },
    { time: "18:40:06", stage: "Patch generated", detail: "Bounded guard patch generated (SHA-256 sealed)" },
    { time: "18:40:08", stage: "Verified", detail: "Independent contract tests passed (8/8 cases)" },
    { time: "18:40:11", stage: "Recovered", detail: "20%/80% canary passed all gates; p95 42 ms" },
  ],
  baseline: {
    requests: 120,
    server_errors: 0,
    failed_assertions: 0,
    correct_responses: 120,
    error_rate: 0.0,
    p95_latency_ms: 38,
    throughput_rps: 42.0,
  },
  alert_windows: [
    { requests: 40, server_errors: 12, error_rate: 0.3, p95_latency_ms: 118 },
    { requests: 40, server_errors: 24, error_rate: 0.6, p95_latency_ms: 164 },
  ],
  recovery: {
    requests: 30,
    server_errors: 0,
    failed_assertions: 0,
    correct_responses: 30,
    error_rate: 0.0,
    p95_latency_ms: 42,
    throughput_rps: 44.5,
  },
  evidence: [
    { id: "EV-LOG-01", path: "runs/INC-001/failure.jsonl", bytes: 4280, sha256: "9b1a7c4d8e2f1098a3b4c5d6e7f8091a" },
    { id: "EV-TRACE-02", path: "runs/INC-001/stacktrace.txt", bytes: 1140, sha256: "4e8c2a1b9d7f6032c1d2e3f4a5b6c7d8" },
  ],
  diagnosis: {
    suspected_cause: "Root cause identified in checkout service: unguarded division by count when cart item count is 0.",
    evidence_ids: ["EV-LOG-01", "EV-TRACE-02"],
    next_check: "Run independent contract tests with empty cart payload and verify 20% canary p95 latency.",
    proposed_fix: "Return 0 when count is falsy before dividing total / count.",
    mode: "demo",
    diagnosed_correctly: true,
    evidence_quotes: [
      { id: "EV-LOG-01", quote: "ZeroDivisionError: division by zero at checkout/summary.py:42" },
    ],
    ai_review: {
      attempts: [
        { provider: "gemini", status: "STANDBY", reason: "Demo mode uses deterministic grounded output" },
        { provider: "offline", status: "PASS", reason: "Grounded to EV-LOG-01 and EV-TRACE-02" },
      ],
    },
  },
  investigation: {
    graph: {
      nodes: [
        { id: "EV-LOG-01", label: "HTTP 500 spike (60% error rate)", kind: "observation" },
        { id: "EV-TRACE-02", label: "ZeroDivisionError: total / count", kind: "observation" },
        { id: "EV-DIFF-03", label: "Recent deploy touched summary.py", kind: "observation" },
        { id: "HYP-01", label: "Guard count == 0 in checkout", kind: "hypothesis" },
      ],
      edges: [
        { source: "EV-LOG-01", target: "HYP-01", relation: "supports" },
        { source: "EV-TRACE-02", target: "HYP-01", relation: "supports" },
        { source: "EV-DIFF-03", target: "HYP-01", relation: "correlates" },
      ],
    },
  },
  repair: {
    kind: "generic-python-v1",
    approval_sha256: "f3c91a8b4d7e20c1a5f982b31d4e6a7c8b9d0e1f2a3b4c5d6e7f8091a2b3c4d5",
    candidate_sha256: "f3c91a8b4d7e20c1a5f982b31d4e6a7c8b9d0e1f2a3b4c5d6e7f8091a2b3c4d5",
    model_generated: false,
    diff: [
      "--- a/checkout/summary.py",
      "+++ b/checkout/summary.py",
      "@@ -40,3 +40,3 @@ def average_order_value(total, count):",
      "- return total / count",
      "+ return total / count if count else 0",
    ].join("\n"),
  },
  after_tests: {
    passed: true,
    status: "PASS",
    runner: "independent-contract-v1",
    baseline: { exit_code: 1, contract_marker: false },
    candidate: { exit_code: 0, contract_marker: true },
  },
  policy_decision: {
    allowed: true,
    reason: "Exact SHA-256 digest verified and independent contract passed.",
    policy: "human-approval-required-for-pr",
    environment: "local-sandbox",
  },
  recovery_proof: {
    decision: "PASS",
    passed: true,
    action: "PROMOTE_CANARY",
    scope: "20% candidate / 80% reference",
    gates: [
      { name: "Canary Error Rate", state: "PASS", observed: "0.0%", required: "<= 1.0%" },
      { name: "P95 Latency Budget", state: "PASS", observed: "42 ms", required: "<= 120 ms" },
      { name: "Contract Assertions", state: "PASS", observed: "8 / 8", required: "8 / 8" },
      { name: "Minimum Sample Count", state: "PASS", observed: "30 req", required: ">= 30 req" },
    ],
  },
  proof_integrity: {
    valid: true,
    meaning: "SHA-256 manifest matches all raw evidence, patch diff, and canary telemetry.",
  },
  proof_recomputed: {
    valid: true,
    decision: "PASS",
    status: "PASS",
  },
  sponsor_receipts: {
    github: {
      status: "AWAITING_PUBLICATION_APPROVAL",
      repo: "redwater-ai/aegis-omega",
      branch: "aegis/fix-inc-001",
      target_path: "checkout/summary.py",
      approval_sha256: "f3c91a8b4d7e20c1a5f982b31d4e6a7c8b9d0e1f2a3b4c5d6e7f8091a2b3c4d5",
    },
    slack_preview: {
      text: "[AEGIS OMEGA] INC-001 (checkout) RESOLVED in 10.86s. Error rate 60.0% -> 0.0%, p95 42 ms. Proof sealed.",
    },
    n8n: {
      status: "READY",
    },
  },
};

export const DEMO_BENCHMARK: BenchmarkSummary = {
  available: true,
  generated_at: "2026-12-06T18:30:00Z",
  provider: "offline",
  sandbox: "auto",
  total_incidents: 6,
  diagnosed_correctly: 6,
  diagnosis_accuracy_pct: 100,
  fixed_with_passing_tests: 6,
  fix_pass_rate_pct: 100,
  resolved_end_to_end: 6,
  mean_resolution_seconds: 12.0,
  assumed_human_baseline_mean_seconds: 1000.0,
  speedup_vs_assumed_human_baseline: 83.3,
  rollback_safety_drill: {
    scenario_id: "null-pointer-deploy",
    incident_id: "DRILL-007",
    status: "ROLLED_BACK",
    rolled_back_cleanly: true,
    elapsed_seconds: 32.55,
  },
  runs: [
    { scenario_id: "null-pointer-deploy", category: "null-pointer", service: "checkout", incident_id: "INC-001", status: "RESOLVED", diagnosed_correctly: true, contract_passed: true, proof_valid: true, elapsed_seconds: 10.86, assumed_human_baseline_seconds: 900 },
    { scenario_id: "wrong-env-config", category: "wrong-env-var", service: "pricing", incident_id: "INC-002", status: "RESOLVED", diagnosed_correctly: true, contract_passed: true, proof_valid: true, elapsed_seconds: 11.06, assumed_human_baseline_seconds: 720 },
    { scenario_id: "slow-query-regression", category: "slow-query", service: "catalog", incident_id: "INC-003", status: "RESOLVED", diagnosed_correctly: true, contract_passed: true, proof_valid: true, elapsed_seconds: 16.78, assumed_human_baseline_seconds: 1200 },
    { scenario_id: "division-zero-crash", category: "division-by-zero", service: "billing", incident_id: "INC-004", status: "RESOLVED", diagnosed_correctly: true, contract_passed: true, proof_valid: true, elapsed_seconds: 10.94, assumed_human_baseline_seconds: 600 },
    { scenario_id: "bad-dependency-schema", category: "dependency-bump", service: "orders", incident_id: "INC-005", status: "RESOLVED", diagnosed_correctly: true, contract_passed: true, proof_valid: true, elapsed_seconds: 11.09, assumed_human_baseline_seconds: 1080 },
    { scenario_id: "memory-cache-leak", category: "memory-leak", service: "session-cache", incident_id: "INC-006", status: "RESOLVED", diagnosed_correctly: true, contract_passed: true, proof_valid: true, elapsed_seconds: 11.28, assumed_human_baseline_seconds: 1500 },
  ],
};

export const DEMO_PROVIDERS: Record<string, boolean> = {
  offline: true,
  ollama: true,
  "docker-model": false,
  gemini: true,
  "gemini-alt": false,
};

export function buildSimulatedIncident(
  scenarioId: string,
  stageIndex: number,
  options: { simulateBadPatch?: boolean; simulateRollback?: boolean }
): Incident {
  const sc = DEMO_SCENARIOS.find((s) => s.id === scenarioId) || DEMO_SCENARIOS[0];
  const allStages = ["Detected", "Investigated", "Patch generated", "Verified", "Recovered"];
  const currentStages = allStages.slice(0, stageIndex + 1);

  const isComplete = stageIndex >= 4;
  let status = "RUNNING";
  if (isComplete) {
    if (options.simulateBadPatch) status = "ESCALATED";
    else if (options.simulateRollback) status = "ROLLED_BACK";
    else status = "RESOLVED";
  }

  const diffMap: Record<string, string> = {
    "null-pointer-deploy": "- return total / count\n+ return total / count if count else 0",
    "wrong-env-config": "- tax_rate = os.getenv('TAX_RATE', '0.08')\n+ tax_rate = float(os.getenv('TAX_RATE', '0.08'))",
    "slow-query-regression": "- items = [lookup(id) for id in ids]\n+ items = batch_lookup_indexed(ids)",
    "division-zero-crash": "- avg = sum(batch) / len(batch)\n+ avg = sum(batch) / len(batch) if batch else 0.0",
    "bad-dependency-schema": "- cents = payload['amount']\n+ cents = payload['amount']['cents'] if isinstance(payload['amount'], dict) else payload['amount']",
    "memory-cache-leak": "- SESSION_CACHE[sid] = data\n+ SESSION_CACHE.set_bounded(sid, data, max_entries=1024)",
  };

  return {
    ...DEMO_INCIDENT_001,
    id: `INC-${String(Math.floor(100 + (scenarioId.length * 17) % 899))}`,
    scenario_id: sc.id,
    scenario_title: `Root cause identified in ${sc.service} service.`,
    category: sc.category,
    service: sc.service,
    status,
    elapsed_seconds: isComplete ? 11.4 : Number(((stageIndex + 1) * 2.1).toFixed(1)),
    timeline: currentStages.map((st, idx) => ({
      time: `18:45:0${idx * 2}`,
      stage: st,
      detail: `${st} for ${sc.service} (${sc.category})`,
    })),
    recovery: isComplete && status === "RESOLVED"
      ? { requests: 30, server_errors: 0, error_rate: 0.0, p95_latency_ms: 42 }
      : { requests: 30, server_errors: status === "ESCALATED" ? 18 : 2, error_rate: status === "ESCALATED" ? 0.6 : 0.06, p95_latency_ms: 145 },
    diagnosis: stageIndex >= 1
      ? {
          ...DEMO_INCIDENT_001.diagnosis,
          suspected_cause: `${sc.issue} (${sc.service} service)`,
        }
      : undefined,
    repair: stageIndex >= 2
      ? {
          ...DEMO_INCIDENT_001.repair,
          diff: `--- a/${sc.service}/handler.py\n+++ b/${sc.service}/handler.py\n@@ -12,2 +12,2 @@\n${diffMap[sc.id] || diffMap["null-pointer-deploy"]}`,
        }
      : undefined,
    after_tests: stageIndex >= 3
      ? {
          passed: !options.simulateBadPatch,
          status: options.simulateBadPatch ? "FAIL" : "PASS",
          runner: "independent-contract-v1",
        }
      : undefined,
    recovery_proof: isComplete
      ? {
          ...DEMO_INCIDENT_001.recovery_proof,
          decision: status === "RESOLVED" ? "PASS" : "FAIL",
          passed: status === "RESOLVED",
          action: status === "ROLLED_BACK" ? "ROLLBACK_EXECUTED" : status === "ESCALATED" ? "BLOCKED_AT_CONTRACT" : "PROMOTE_CANARY",
        }
      : undefined,
    proof_integrity: isComplete ? { valid: status === "RESOLVED", meaning: "SHA-256 manifest verified." } : undefined,
  };
}
