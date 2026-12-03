"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import WarRoomView from "../incident-war-room/panel";
import ObservabilityView from "../live-observability/panel";
import CausalGraphView from "../causal-graph-explorer/panel";
import AIConsoleView from "../ai-investigation-console/panel";
import RemediationView from "../remediation-workbench/panel";
import ApprovalsView from "../approvals/panel";
import RecoveryProofView from "../recovery-proof/panel";
import HistoryView from "../incident-memory/panel";
import SettingsView from "../admin-settings/panel";
import BenchmarkView from "../components/benchmark-panel";
import { StatusBadge } from "../components/shared";
import type { ApiState, BenchmarkSummary, Incident, ScenarioInfo } from "./types";

const NAV_ITEMS = [
  { id: "incident-war-room", label: "Incident Command Center" },
  { id: "live-observability", label: "Live Observability" },
  { id: "causal-graph-explorer", label: "Root-Cause Graph" },
  { id: "ai-investigation-console", label: "AI Investigation" },
  { id: "remediation-workbench", label: "Remediation & Diff" },
  { id: "approvals", label: "Approvals & Policy" },
  { id: "recovery-proof", label: "Recovery & Proof" },
  { id: "benchmark", label: "Phase 4 Benchmark" },
  { id: "incident-memory", label: "Incident History" },
  { id: "admin-settings", label: "Settings & Providers" },
] as const;

type TabId = (typeof NAV_ITEMS)[number]["id"];

export default function Home() {
  const [token, setToken] = useState("");
  const [tab, setTab] = useState<TabId>("incident-war-room");
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([]);
  const [scenarioId, setScenarioId] = useState("null-pointer-deploy");
  const [provider, setProvider] = useState("offline");
  const [consent, setConsent] = useState(false);
  const [simulateBadPatch, setSimulateBadPatch] = useState(false);
  const [simulateRollback, setSimulateRollback] = useState(false);

  const [repo, setRepo] = useState("");
  const [allowExternal, setAllowExternal] = useState(false);
  const [approvePr, setApprovePr] = useState(false);
  const [notifyN8n, setNotifyN8n] = useState(false);

  const [state, setState] = useState<ApiState>({ busy: false, incident: null, error: null });
  const [inspectedIncident, setInspectedIncident] = useState<Incident | null>(null);
  const [history, setHistory] = useState<Incident[] | null>(null);
  const [benchmark, setBenchmark] = useState<BenchmarkSummary | null>(null);
  const [providers, setProviders] = useState<Record<string, boolean> | null>(null);
  const [proofCheck, setProofCheck] = useState<unknown>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [error, setError] = useState("");
  const wasBusyRef = useRef(false);

  const request = useCallback(
    async <T,>(path: string, options: RequestInit = {}): Promise<T> => {
      const response = await fetch("/control/" + path, {
        ...options,
        headers: {
          Authorization: "Bearer " + token,
          "Content-Type": "application/json",
          ...options.headers,
        },
        cache: "no-store",
      });
      if (!response.ok) {
        let detail = "";
        try {
          const body = (await response.json()) as { detail?: string };
          detail = body?.detail ? ` (${body.detail})` : "";
        } catch {
          // ignore non-json body
        }
        throw Error(`API returned ${response.status}${detail}`);
      }
      return (await response.json()) as T;
    },
    [token]
  );

  const loadMetadata = useCallback(async () => {
    if (!token) return;
    try {
      const [sc, bm, hist, prov] = await Promise.all([
        request<ScenarioInfo[]>("scenarios"),
        request<BenchmarkSummary>("benchmark"),
        request<Incident[]>("history"),
        request<Record<string, boolean>>("ai/providers"),
      ]);
      setScenarios(sc);
      setBenchmark(bm);
      setHistory(hist);
      setProviders(prov);
      setError("");
    } catch (e) {
      setError(String(e));
    }
  }, [token, request]);

  useEffect(() => {
    if (!token) return;
    void loadMetadata();
    let stopped = false;
    async function tick() {
      try {
        const s = await request<ApiState>("state");
        if (!stopped) {
          setState(s);
          setError("");
        }
      } catch (e) {
        if (!stopped) setError(String(e));
      }
    }
    void tick();
    const interval = setInterval(tick, 1000);
    return () => {
      stopped = true;
      clearInterval(interval);
    };
  }, [token, request, loadMetadata]);

  useEffect(() => {
    if (wasBusyRef.current && !state.busy && token) {
      void loadMetadata();
    }
    wasBusyRef.current = state.busy;
  }, [state.busy, token, loadMetadata]);

  async function breakAndRun(overrideScenario?: string) {
    const target = overrideScenario || scenarioId;
    try {
      setProofCheck(null);
      setActionMessage("");
      setInspectedIncident(null);
      await request("incidents/run", {
        method: "POST",
        body: JSON.stringify({
          scenario_id: target,
          provider,
          sandbox: "auto",
          consent_external: consent,
          simulate_bad_patch: simulateBadPatch,
          simulate_rollback: simulateRollback,
          repo: repo.trim() || null,
          approve_pr: approvePr,
          allow_external: allowExternal,
          notify_n8n: notifyN8n,
        }),
      });
      setState(await request<ApiState>("state"));
      setTab("incident-war-room");
    } catch (e) {
      setError(String(e));
    }
  }

  async function runBenchmark() {
    try {
      await request("benchmark", { method: "POST" });
      setState(await request<ApiState>("state"));
      setTab("benchmark");
    } catch (e) {
      setError(String(e));
    }
  }

  async function loadHistory() {
    try {
      setHistory(await request<Incident[]>("history"));
    } catch (e) {
      setError(String(e));
    }
  }

  async function verifyProof() {
    if (!incident) return;
    try {
      setProofCheck(await request(`proofs/${encodeURIComponent(incident.id)}`));
    } catch (e) {
      setError(String(e));
    }
  }

  async function planPrForIncident(targetRepo: string) {
    if (!incident) return;
    try {
      setActionMessage("");
      const res = await request<{ plan: { approval_sha256: string }; incident: Incident }>(
        `incidents/${encodeURIComponent(incident.id)}/pr/plan`,
        { method: "POST", body: JSON.stringify({ repo: targetRepo }) }
      );
      if (inspectedIncident) setInspectedIncident(res.incident);
      else setState((prev) => ({ ...prev, incident: res.incident }));
      setActionMessage(`PR plan ready (approval SHA-256: ${res.plan.approval_sha256.slice(0, 16)}...)`);
      setError("");
    } catch (e) {
      setError(String(e));
    }
  }

  async function publishPrForIncident(targetRepo: string, approveSha256: string, consentExternal: boolean) {
    if (!incident) return;
    try {
      setActionMessage("");
      const res = await request<{ receipt: { url?: string; status: string }; incident: Incident }>(
        `incidents/${encodeURIComponent(incident.id)}/pr`,
        {
          method: "POST",
          body: JSON.stringify({ repo: targetRepo, approve_sha256: approveSha256, allow_external: consentExternal }),
        }
      );
      if (inspectedIncident) setInspectedIncident(res.incident);
      else setState((prev) => ({ ...prev, incident: res.incident }));
      setActionMessage(`Draft PR created: ${res.receipt.url || res.receipt.status}`);
      setError("");
    } catch (e) {
      setError(String(e));
    }
  }

  async function notifyForIncident(consentExternal: boolean) {
    if (!incident) return;
    try {
      setActionMessage("");
      const res = await request<{ receipt: { status: string }; incident: Incident }>(
        `incidents/${encodeURIComponent(incident.id)}/notify`,
        { method: "POST", body: JSON.stringify({ allow_external: consentExternal }) }
      );
      if (inspectedIncident) setInspectedIncident(res.incident);
      else setState((prev) => ({ ...prev, incident: res.incident }));
      setActionMessage(`n8n/Slack notification status: ${res.receipt.status}`);
      setError("");
    } catch (e) {
      setError(String(e));
    }
  }

  const incident = state.busy ? state.incident : inspectedIncident || state.incident;
  const isCloud = ["gemini", "gemini-alt"].includes(provider);
  const canRun = Boolean(token) && !state.busy && !(isCloud && !consent);

  const activeMetrics = {
    baseline: incident?.baseline,
    failure: incident?.alert_windows?.[1] || incident?.alert_windows?.[0],
    recovery: incident?.recovery,
    rollback: incident?.rollback,
  };

  function renderPanel() {
    switch (tab) {
      case "incident-war-room":
        return (
          <WarRoomView
            incident={incident}
            scenarios={scenarios}
            selectedScenarioId={scenarioId}
            onSelectScenario={(id) => setScenarioId(id)}
          />
        );
      case "live-observability":
        return <ObservabilityView data={activeMetrics} />;
      case "causal-graph-explorer":
        return <CausalGraphView incident={incident} />;
      case "ai-investigation-console":
        return <AIConsoleView incident={incident} />;
      case "remediation-workbench":
        return <RemediationView incident={incident} onOpenApprovals={() => setTab("approvals")} />;
      case "approvals":
        return (
          <ApprovalsView
            incident={incident}
            repo={repo}
            onRepoChange={setRepo}
            canAct={Boolean(token && incident && !state.busy)}
            onPlanPr={planPrForIncident}
            onPublishPr={publishPrForIncident}
            onNotify={notifyForIncident}
            actionMessage={actionMessage}
          />
        );
      case "recovery-proof":
        return (
          <RecoveryProofView
            incident={incident}
            proofCheck={proofCheck}
            onVerifyProof={verifyProof}
            canVerify={Boolean(token && incident && !state.busy)}
          />
        );
      case "benchmark":
        return (
          <BenchmarkView
            benchmark={benchmark}
            busy={state.busy}
            canRun={Boolean(token)}
            onRunBenchmark={runBenchmark}
            onRunScenario={(id) => {
              setScenarioId(id);
              void breakAndRun(id);
            }}
          />
        );
      case "incident-memory":
        return (
          <HistoryView
            history={history}
            onLoadHistory={loadHistory}
            onInspectIncident={(inc) => {
              setInspectedIncident(inc);
              setProofCheck(null);
              setTab("incident-war-room");
            }}
            canLoad={Boolean(token)}
          />
        );
      case "admin-settings":
        return (
          <SettingsView
            providers={providers}
            provider={provider}
            consent={consent}
            repo={repo}
            onRepoChange={setRepo}
            approvePr={approvePr}
            onApprovePrChange={setApprovePr}
            notifyN8n={notifyN8n}
            onNotifyN8nChange={setNotifyN8n}
            allowExternal={allowExternal}
            onAllowExternalChange={setAllowExternal}
            onRefreshProviders={loadMetadata}
            canRefresh={Boolean(token)}
          />
        );
      default:
        return null;
    }
  }

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">Ω</div>
          <div>
            <div className="brand-title">Aegis Omega</div>
            <span className="brand-sub">AI ON-CALL ENGINEER</span>
          </div>
        </div>

        <nav className="nav-list" aria-label="Command Center Navigation">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-item ${tab === item.id ? "active" : ""}`}
              onClick={() => setTab(item.id)}
            >
              {item.label}
            </button>
          ))}
        </nav>

        <div className="sidebar-foot">
          <div className="agent-card">
            <div className="agent-head">
              <span>AI ENGINEER</span>
              <span className={`dot ${state.busy ? "busy" : token ? "ok" : ""}`} />
            </div>
            <div className="stat-row">
              <span>API Status</span>
              <strong>{state.busy ? "Running" : token ? "Connected" : "Token needed"}</strong>
            </div>
            <div className="stat-row">
              <span>Fix Pass Rate</span>
              <strong>{benchmark?.fix_pass_rate_pct != null ? `${benchmark.fix_pass_rate_pct}%` : "—"}</strong>
            </div>
            <div className="stat-row">
              <span>Mean MTTR</span>
              <strong>{benchmark?.mean_resolution_seconds != null ? `${benchmark.mean_resolution_seconds}s` : "—"}</strong>
            </div>
            <div className="stat-row">
              <span>Recorded Runs</span>
              <strong>{history ? history.length : "—"}</strong>
            </div>
          </div>
        </div>
      </aside>

      <main className="content">
        <header className="topbar">
          <div className="breadcrumb">
            <span>Aegis Command Center</span>
            <span>›</span>
            <b>{incident ? `${incident.scenario_id || "checkout"} (${incident.id})` : scenarioId}</b>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <StatusBadge status={state.busy ? "RUNNING" : incident?.status || "STANDBY"} />
            {inspectedIncident && !state.busy && (
              <button className="btn" style={{ padding: "4px 10px", fontSize: 11.5 }} onClick={() => setInspectedIncident(null)}>
                Clear preview
              </button>
            )}
          </div>
        </header>

        <section className="hero-banner">
          <div className="hero-title-card">
            <span className="eyebrow">Live Incident Response · Local Control Plane</span>
            <h1>Aegis Omega</h1>
            <p>Detect faults, ground root causes, verify patches in isolation, and prove canary recovery.</p>
          </div>

          <div className="kpi-card">
            <span className="kpi-label">Incident State</span>
            <div className="kpi-value" style={{ fontSize: 18 }}>
              <StatusBadge status={state.busy ? "RUNNING" : incident?.status || "STANDBY"} />
            </div>
            <span className="kpi-sub">{incident?.service || "Select scenario"}</span>
          </div>

          <div className="kpi-card">
            <span className="kpi-label">Phase 4 Accuracy</span>
            <div className="kpi-value">{benchmark?.diagnosis_accuracy_pct != null ? `${benchmark.diagnosis_accuracy_pct}%` : "—"}</div>
            <span className="kpi-sub">
              {benchmark?.total_incidents ? `${benchmark.diagnosed_correctly}/${benchmark.total_incidents} diagnosed` : "Run benchmark"}
            </span>
          </div>

          <div className="kpi-card">
            <span className="kpi-label">Resolution Time</span>
            <div className="kpi-value">{incident?.elapsed_seconds != null ? `${incident.elapsed_seconds}s` : "—"}</div>
            <span className="kpi-sub">
              {benchmark?.speedup_vs_assumed_human_baseline ? `${benchmark.speedup_vs_assumed_human_baseline}x vs human baseline` : "Local wall-clock"}
            </span>
          </div>

          <div className="kpi-card">
            <span className="kpi-label">Recovery Proof</span>
            <div className="kpi-value" style={{ fontSize: 18 }}>
              <StatusBadge status={incident?.proof_integrity?.valid ? "PASS" : incident?.proof_integrity ? "FAIL" : "STANDBY"} />
            </div>
            <span className="kpi-sub">SHA-256 manifest + recompute</span>
          </div>
        </section>

        <section className="control-bar" aria-label="Incident launcher">
          <div className="field">
            <label htmlFor="api-token">Local API Bearer Token</label>
            <input
              id="api-token"
              type="password"
              placeholder="Paste token from public-api"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              autoComplete="off"
            />
          </div>

          <div className="field grow">
            <label htmlFor="scenario-select">Seeded Incident Scenario</label>
            <select id="scenario-select" value={scenarioId} onChange={(e) => setScenarioId(e.target.value)}>
              {(scenarios.length
                ? scenarios
                : [
                    { id: "null-pointer-deploy", title: "Missing key regression on checkout deploy", category: "null-pointer", service: "checkout", issue: "" },
                    { id: "wrong-env-config", title: "Unparsed env var string in pricing tax calculation", category: "wrong-env-var", service: "pricing", issue: "" },
                    { id: "slow-query-regression", title: "N+1 unindexed lookup latency regression in catalog", category: "slow-query", service: "catalog", issue: "" },
                    { id: "division-zero-crash", title: "ZeroDivisionError on empty order summary batch", category: "division-by-zero", service: "billing", issue: "" },
                    { id: "bad-dependency-schema", title: "Upstream SDK bump sends structured amount object", category: "dependency-bump", service: "orders", issue: "" },
                    { id: "memory-cache-leak", title: "Unbounded session cache growth causes memory limit failure", category: "memory-leak", service: "session-cache", issue: "" },
                  ]
              ).map((sc) => (
                <option key={sc.id} value={sc.id}>
                  {sc.id} ({sc.service})
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label htmlFor="ai-mode">AI Provider Mode</label>
            <select
              id="ai-mode"
              value={provider}
              onChange={(e) => {
                setProvider(e.target.value);
                setConsent(false);
              }}
            >
              {["offline", "auto", "local", "ollama", "docker-model", "gemini", "gemini-alt"].map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>

          <div className="actions">
            <button type="button" className="btn btn-break" disabled={!canRun} onClick={() => void breakAndRun()}>
              {state.busy ? "Running Incident…" : "Break Production & Run"}
            </button>
            <button type="button" className="btn btn-primary" disabled={!token || state.busy} onClick={() => void runBenchmark()}>
              Run Benchmark
            </button>
          </div>

          <div className="check-row" style={{ width: "100%", paddingTop: 2, paddingBottom: 0 }}>
            <label>
              <input type="checkbox" checked={simulateBadPatch} onChange={(e) => setSimulateBadPatch(e.target.checked)} />
              Simulate bad patch (blocks at contract gate)
            </label>
            <label>
              <input type="checkbox" checked={simulateRollback} onChange={(e) => setSimulateRollback(e.target.checked)} />
              Simulate post-deploy fault (triggers auto-rollback)
            </label>
            {provider !== "offline" && (
              <label>
                <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
                Allow cloud AI to inspect redacted synthetic evidence
              </label>
            )}
          </div>
        </section>

        {(error || state.error) && <div className="notice-err">{error || state.error}</div>}

        {renderPanel()}

        <footer className="muted" style={{ fontSize: 11.5, paddingTop: 8 }}>
          Local synthetic traffic and verified recovery gates only. No automatic production deployment or unapproved external mutation.
        </footer>
      </main>
    </div>
  );
}
