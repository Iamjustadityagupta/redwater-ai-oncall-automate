export type TimelineEvent = {
  time: string;
  stage: string;
  detail: string;
};

export type MetricSummary = {
  requests?: number;
  server_errors?: number;
  failed_assertions?: number;
  correct_responses?: number;
  error_rate?: number | null;
  observation_seconds?: number;
  p95_latency_ms?: number | null;
  latency_samples?: number;
  throughput_rps?: number;
};

export type RecoveryGateItem = {
  name: string;
  state: string;
  observed: unknown;
  required: unknown;
};

export type RecoveryProof = {
  decision?: string;
  passed?: boolean;
  action?: string;
  scope?: string;
  gates?: RecoveryGateItem[];
  checks?: Record<string, boolean>;
};

export type VerificationOptions = {
  hosted: boolean;
  docker: {ready:boolean; message:string; mode?:"hosted"};
  checks: Record<string,{scenarios:string[]; model?:string; run:string}>;
};

export type Grade = {
  predicted?: string | null;
  expected?: string;
  correct?: boolean;
  verdict?: string;
  cited?: boolean;
};

export type Incident = {
  latency_budget_ms?: number;
  replay?: {
    engine?: string;
    passed?: boolean;
    requests?: number;
    trace_sha256?: string;
    before?: {failed: number; p95_ms: number};
    after?: {failed: number; p95_ms: number};
  };
  docker_receipt?: {image:string; run:string; approval_sha256:string};
  id: string;
  scenario_id?: string;
  recovery_plan?: {known_repair:boolean; alternate_gemini:boolean; sandbox:string};
  provider_switch?: {from:string;to:string;step:string;reason:string};
  fallback_reason?: string;
  scenario_title?: string;
  category?: string;
  service?: string;
  status: string;
  started_at?: string;
  finished_at?: string;
  elapsed_seconds?: number;
  assumed_human_baseline_seconds?: number;
  provider?: string;
  mode?: string;
  error?: string;
  timeline?: TimelineEvent[];
  baseline?: MetricSummary;
  alert_windows?: MetricSummary[];
  failure_metrics?: string;
  recovery?: MetricSummary;
  rollback?: MetricSummary;
  canary?: {
    candidate?: MetricSummary;
    reference?: MetricSummary;
    candidate_share?: number;
    routing?: string;
  };
  evidence?: Array<{ id?: string; path?: string; sha256?: string; bytes?: number }>;
  diagnosis?: {
    grade?: Grade;
    ai_error?: string;
    ai_reason?: string;
    suspected_cause?: string;
    evidence_ids?: string[];
    next_check?: string;
    proposed_fix?: string;
    mode?: string;
    diagnosed_correctly?: boolean | null;
    evidence_quotes?: Array<{ id?: string; quote?: string }>;
    ai_review?: { selected_provider?: string; attempts?: Array<{ provider: string; status: string; reason?: string }> };
  };
  investigation?: {
    triage?: unknown;
    diagnosis?: unknown;
    graph?: {
      nodes: Array<{ id: string; label: string; kind: string }>;
      edges: Array<{ source: string; target: string; relation: string }>;
      notice?: string;
    };
    plan?: unknown;
    risk?: unknown;
  };
  repair?: {
    derivation?: {rule: string; start_line: number; end_line: number; reason: string} | null;
    kind?: string;
    approval_sha256?: string;
    candidate_sha256?: string;
    sha256?: string;
    diff?: string;
    model_generated?: boolean;
    patch_provider?: string;
  };
  after_tests?: {
    passed?: boolean;
    status?: string;
    runner?: string;
    execution_id?: string;
    baseline?: { exit_code?: number; contract_marker?: boolean };
    candidate?: { exit_code?: number; contract_marker?: boolean };
  };
  policy_decision?: {
    allowed?: boolean;
    reason?: string;
    policy?: string;
    environment?: string;
  };
  recovery_proof?: RecoveryProof;
  reference_proof?: RecoveryProof;
  proof_integrity?: { authenticated?: boolean; key_id?: string; valid?: boolean; errors?: string[]; meaning?: string };
  proof_recomputed?: { valid?: boolean; decision?: string; status?: string; reason?: string };
  sponsor_receipts?: {
    olostep?: { provider?: string; status?: string; query?: string; references?: Array<{ title?: string; url?: string; description?: string }> };
    keploy?: { http_requests?: number; scope?: string; candidate_sha256?: string; proposal_sha256?: string; status?: string; exit_code?: number; reason?: string };
    github?: { status?: string; repo?: string; branch?: string; url?: string; number?: number; approval_sha256?: string; target_path?: string };
    slack_preview?: { text?: string };
    n8n?: { status?: string; reason?: string };
  };
};

export type ScenarioInfo = {
  id: string;
  title: string;
  category: string;
  service: string;
  severity?: string;
  issue: string;
  assumed_human_baseline_seconds?: number;
  latency_budget_ms?: number;
};

export type BenchmarkSummary = {
  available?: boolean;
  generated_at?: string;
  provider?: string;
  sandbox?: string;
  total_incidents?: number;
  diagnosed_correctly?: number | null;
  diagnosis_accuracy_pct?: number | null;
  replays_passed?: number;
  graded_incidents?: number;
  fixed_with_passing_tests?: number;
  fix_pass_rate_pct?: number;
  ollama_verified?: number;
  resolved_end_to_end?: number;
  mean_resolution_seconds?: number | null;
  rollback_safety_drill?: {
    scenario_id: string;
    incident_id: string;
    status: string;
    rolled_back_cleanly: boolean;
    elapsed_seconds: number;
  };
  runs?: Array<{
    scenario_id: string;
    category: string;
    service: string;
    incident_id: string;
    status: string;
    diagnosed_correctly: boolean | null;
    patch_provider?: string;
    diagnosis_source?: string;
    replayed?: boolean;
    grade?: Grade;
    verified?: boolean;
    contract_passed: boolean;
    proof_valid: boolean;
    elapsed_seconds: number;
  }>;
  note?: string;
};

export type ApiState = {
  benchmark_progress?: {done:number; total:number; label:string; provider:string};
  busy: boolean;
  incident: Incident | null;
  error: string | null;
};
