"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { EvidenceIntake, RepositoryScanner, MonitorControls } from "../components/operator-tools";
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
import { NotificationBell, ToastStack, type NotificationItem } from "../components/notifications";
import {
  DEMO_BENCHMARK,
  DEMO_INCIDENT_001,
  DEMO_PROVIDERS,
  DEMO_SCENARIOS,
  buildSimulatedIncident,
} from "../components/demo-data";
import type { ApiState, BenchmarkSummary, Incident, ScenarioInfo } from "./types";

const NAV_ITEMS = [
  { id: "incident-war-room", label: "Command Center", title: "Incident Command Center" },
  { id: "evidence-intake", label: "Add Files / Your Logs", title: "Incident Evidence" },
  { id: "repository-scan", label: "Repository Scan", title: "Repository Scan" },
  { id: "monitor-controls", label: "Monitoring & Checks", title: "Monitoring & Process Checks" },
  { id: "live-observability", label: "Live Observability", title: "Live Observability" },
  { id: "benchmark", label: "Incident Intelligence", title: "Incident Intelligence & Benchmark" },
  { id: "causal-graph-explorer", label: "Root Cause Graph", title: "Root Cause Graph" },
  { id: "ai-investigation-console", label: "AI Investigation", title: "AI Investigation" },
  { id: "remediation-workbench", label: "Remediation", title: "Remediation & Repair Viewer" },
  { id: "approvals", label: "Approvals", title: "Approvals & Policy" },
  { id: "recovery-proof", label: "Recovery Proof", title: "Recovery Proof" },
  { id: "incident-memory", label: "Incident History", title: "Incident History" },
  { id: "admin-settings", label: "Settings", title: "Settings & Providers" },
] as const;

type TabId = (typeof NAV_ITEMS)[number]["id"];

export default function Home() {
  const [token, setToken] = useState("");
  const [tab, setTab] = useState<TabId>("incident-war-room");
  const [launcherOpen, setLauncherOpen] = useState(false);

  const [scenarios, setScenarios] = useState<ScenarioInfo[]>(DEMO_SCENARIOS);
  const [scenarioId, setScenarioId] = useState("null-pointer-deploy");
  const [provider, setProvider] = useState("offline");
  const [sandbox, setSandbox] = useState("auto");
  const [consent, setConsent] = useState(false);
  const [simulateBadPatch, setSimulateBadPatch] = useState(false);
  const [simulateRollback, setSimulateRollback] = useState(false);

  const [repo, setRepo] = useState("");
  const [allowExternal, setAllowExternal] = useState(false);
  const [approvePr, setApprovePr] = useState(false);
  const [notifyN8n, setNotifyN8n] = useState(false);

  const [state, setState] = useState<ApiState>({
    busy: false,
    incident: DEMO_INCIDENT_001,
    error: null,
  });
  const [inspectedIncident, setInspectedIncident] = useState<Incident | null>(null);
  const [history, setHistory] = useState<Incident[] | null>([DEMO_INCIDENT_001]);
  const [benchmark, setBenchmark] = useState<BenchmarkSummary | null>(DEMO_BENCHMARK);
  const [providers, setProviders] = useState<Record<string, boolean> | null>(DEMO_PROVIDERS);
  const [proofCheck, setProofCheck] = useState<unknown>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [error, setError] = useState("");

  const [notifications, setNotifications] = useState<NotificationItem[]>([
    {
      id: "init-1",
      time: "18:40:11",
      title: "INC-001 Recovery Verified",
      detail: "checkout service recovered (0.0% error rate, p95 42 ms).",
      level: "ok",
    },
  ]);
  const [toasts, setToasts] = useState<NotificationItem[]>([]);

  const wasBusyRef = useRef(false);
  const simTimersRef = useRef<Array<ReturnType<typeof setTimeout>>>([]);
  const isDemoMode = !token.trim();
  const [liveConnected, setLiveConnected] = useState(false);

  function changeToken(value: string) {
    simTimersRef.current.forEach(clearTimeout);
    simTimersRef.current = [];
    setLiveConnected(false);
    setInspectedIncident(null);
    setProofCheck(null);
    setActionMessage("");
    setError("");
    setNotifications([]);
    setToasts([]);
    setToken(value.trim());
    const demo = !value.trim();
    setState({ busy: false, incident: demo ? DEMO_INCIDENT_001 : null, error: null });
    setHistory(demo ? [DEMO_INCIDENT_001] : null);
    setScenarios(demo ? DEMO_SCENARIOS : []);
    setBenchmark(demo ? DEMO_BENCHMARK : null);
    setProviders(demo ? DEMO_PROVIDERS : null);
  }

  const pushNotification = useCallback((title: string, detail: string, level: "ok" | "warn" | "err" = "ok") => {
    const now = new Date();
    const time = now.toTimeString().slice(0, 8);
    const item: NotificationItem = {
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      time,
      title,
      detail,
      level,
    };
    setNotifications((prev) => [item, ...prev].slice(0, 20));
    setToasts((prev) => [...prev.slice(-2), item]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== item.id));
    }, 4500);
  }, []);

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
    if (!token.trim()) {
      setScenarios(DEMO_SCENARIOS);
      setBenchmark(DEMO_BENCHMARK);
      setProviders(DEMO_PROVIDERS);
      return;
    }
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
    if (!token.trim()) return;
    void loadMetadata();
    let stopped = false;
    async function tick() {
      try {
        const s = await request<ApiState>("state");
        if (!stopped) {
          setState(s);
          setLiveConnected(true);
          setError("");
        }
      } catch (e) {
        if (!stopped) { setLiveConnected(false); setError(String(e)); }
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
    if (wasBusyRef.current && !state.busy && token.trim()) {
      void loadMetadata();
    }
    wasBusyRef.current = state.busy;
  }, [state.busy, token, loadMetadata]);

  useEffect(() => {
    return () => {
      simTimersRef.current.forEach(clearTimeout);
    };
  }, []);

  async function breakAndRun(overrideScenario?: string) {
    const target = overrideScenario || scenarioId;
    setLauncherOpen(false);
    setProofCheck(null);
    setActionMessage("");
    setInspectedIncident(null);

    if (isDemoMode) {
      simTimersRef.current.forEach(clearTimeout);
      simTimersRef.current = [];
      const stageLabels = ["Detected", "Investigated", "Patch generated", "Verified", "Recovered"];
      pushNotification("Fault Injected (Demo)", `Running scenario ${target}...`, "warn");

      stageLabels.forEach((stageName, idx) => {
        const timer = setTimeout(() => {
          const simInc = buildSimulatedIncident(target, idx, {
            simulateBadPatch,
            simulateRollback,
          });
          const done = idx === 4;
          setState({ busy: !done, incident: simInc, error: null });

          if (done) {
            setHistory((prev) => [simInc, ...(prev || []).filter((i) => i.id !== simInc.id)]);
            const lvl = simInc.status === "RESOLVED" ? "ok" : simInc.status === "ROLLED_BACK" ? "warn" : "err";
            pushNotification(`${simInc.id} ${simInc.status}`, `${simInc.service} finished with status ${simInc.status}.`, lvl);
          } else {
            pushNotification(`Stage: ${stageName}`, `${simInc.service} — ${stageName} complete.`, "ok");
          }
        }, idx * 750);
        simTimersRef.current.push(timer);
      });
      setTab("incident-war-room");
      return;
    }

    try {
      await request("incidents/run", {
        method: "POST",
        body: JSON.stringify({
          scenario_id: target,
          provider,
          sandbox,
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
      pushNotification("Live Incident Started", `Triggered ${target} on local API.`, "warn");
      setTab("incident-war-room");
    } catch (e) {
      setError(String(e));
    }
  }

  async function runBenchmark() {
    if (isDemoMode) {
      setBenchmark({ ...DEMO_BENCHMARK, generated_at: new Date().toISOString() });
      pushNotification("Benchmark Refreshed", "6/6 scenarios resolved (100% contract pass rate).", "ok");
      setTab("benchmark");
      return;
    }
    try {
      await request("benchmark", { method: "POST" });
      setState(await request<ApiState>("state"));
      setTab("benchmark");
    } catch (e) {
      setError(String(e));
    }
  }

  async function loadHistory() {
    if (isDemoMode) {
      setHistory((prev) => (prev?.length ? prev : [DEMO_INCIDENT_001]));
      return;
    }
    try {
      setHistory(await request<Incident[]>("history"));
    } catch (e) {
      setError(String(e));
    }
  }

  async function verifyProof() {
    if (!incident) return;
    if (isDemoMode) {
      setProofCheck({
        incident_id: incident.id,
        mode: "simulation-only",
        verified: false,
        simulated_decision: incident.recovery_proof?.decision || "UNKNOWN",
        note: "No SHA-256 manifest or live target was independently verified.",
      });
      pushNotification("Demo proof preview", "Illustrative data only; no proof was recomputed.", "warn");
      return;
    }
    try {
      setProofCheck(await request(`proofs/${encodeURIComponent(incident.id)}`));
    } catch (e) {
      setError(String(e));
    }
  }

  async function planPrForIncident(targetRepo: string) {
    if (!incident) return;
    if (isDemoMode) {
      const sha = incident.repair?.approval_sha256 || "f3c91a8b4d7e20c1";
      const updated: Incident = {
        ...incident,
        sponsor_receipts: {
          ...incident.sponsor_receipts,
          github: {
            status: "AWAITING_PUBLICATION_APPROVAL",
            repo: targetRepo,
            branch: `aegis/fix-${incident.id.toLowerCase()}`,
            target_path: `${incident.service || "checkout"}/handler.py`,
            approval_sha256: sha,
          },
        },
      };
      if (inspectedIncident) setInspectedIncident(updated);
      else setState((prev) => ({ ...prev, incident: updated }));
      setActionMessage(`PR plan ready (approval SHA-256: ${sha.slice(0, 16)}...)`);
      pushNotification("Simulated PR plan", "Example digest only; no real approval was sealed.", "warn");
      return;
    }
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
    if (isDemoMode) {
      const updated: Incident = {
        ...incident,
        sponsor_receipts: {
          ...incident.sponsor_receipts,
          github: {
            ...incident.sponsor_receipts?.github,
            status: "SIMULATED_NOT_PUBLISHED",
            repo: targetRepo,
            url: undefined,
            number: undefined,
            approval_sha256: approveSha256,
          },
        },
      };
      if (inspectedIncident) setInspectedIncident(updated);
      else setState((prev) => ({ ...prev, incident: updated }));
      setActionMessage("Simulation only: no GitHub PR was created.");
      pushNotification("Simulated draft PR", "No request was sent to GitHub.", "warn");
      return;
    }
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
    if (isDemoMode) {
      const updated: Incident = {
        ...incident,
        sponsor_receipts: {
          ...incident.sponsor_receipts,
          n8n: { status: "SENT_DEMO" },
        },
      };
      if (inspectedIncident) setInspectedIncident(updated);
      else setState((prev) => ({ ...prev, incident: updated }));
      setActionMessage("n8n/Slack notification status: SENT_DEMO");
      pushNotification("Simulated notification", "No message was sent to Slack or n8n.", "warn");
      return;
    }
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
  const canRun = (isDemoMode || liveConnected) && !state.busy && !(isCloud && !consent);
  const activeNav = NAV_ITEMS.find((n) => n.id === tab) || NAV_ITEMS[0];

  const activeMetrics = {
    baseline: incident?.baseline,
    failure: incident?.alert_windows?.[1] || incident?.alert_windows?.[0],
    recovery: incident?.recovery,
    rollback: incident?.rollback,
  };

  function renderPanel() {
    switch (tab) {
      case "evidence-intake": return <EvidenceIntake key={token} request={request} connected={liveConnected} />;
      case "repository-scan": return <RepositoryScanner key={token} request={request} connected={liveConnected} />;
      case "monitor-controls": return <MonitorControls key={token} request={request} connected={liveConnected} incident={incident} />;
      case "incident-war-room":
        return (
          <WarRoomView
            incident={incident}
            scenarios={scenarios}
            selectedScenarioId={scenarioId}
            onSelectScenario={(id) => setScenarioId(id)}
            busy={state.busy}
          />
        );
      case "live-observability":
        return <ObservabilityView data={activeMetrics} incident={incident} />;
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
            canAct={Boolean(incident && !state.busy && (isDemoMode || liveConnected))}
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
            canVerify={Boolean(incident && !state.busy && (isDemoMode || liveConnected))}
          />
        );
      case "benchmark":
        return (
          <BenchmarkView
            benchmark={benchmark}
            busy={state.busy}
            canRun={!state.busy && (isDemoMode || liveConnected)}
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
            canLoad={true}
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
            canRefresh={true}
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
          <div className="brand-mark" aria-hidden="true">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <polyline points="20 6 9 17 4 12" />
            </svg>
          </div>
          <div>
            <div className="brand-title">AEGIS OMEGA</div>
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
              <span className="nav-dot" aria-hidden="true" />
              <span>{item.label}</span>
            </button>
          ))}
        </nav>

        <div className="sidebar-foot">
          <div className="agent-card">
            <div className="agent-head">
              <span>{isDemoMode ? "DEMO MODE" : liveConnected ? "LIVE API" : "API DISCONNECTED"}</span>
              <span className={`dot ${state.busy ? "busy" : "ok"}`} />
            </div>
            <div className="stat-row">
              <span>Pass Rate</span>
              <strong>{benchmark?.fix_pass_rate_pct != null ? `${benchmark.fix_pass_rate_pct}%` : "—"}</strong>
            </div>
            <div className="stat-row">
              <span>Mean MTTR</span>
              <strong>{benchmark?.mean_resolution_seconds != null ? `${benchmark.mean_resolution_seconds}s` : "—"}</strong>
            </div>
            <div className="stat-row">
              <span>Runs</span>
              <strong>{history ? history.length : "—"}</strong>
            </div>
          </div>
        </div>
      </aside>

      <main className="content">
        <header className="topbar">
          <h1 className="page-title">{activeNav.title}</h1>

          <div className="topbar-actions">
            <div className="status-indicator">
              <span className={`dot ${state.busy ? "busy" : incident?.status === "ESCALATED" ? "err" : "ok"}`} />
              <span>{state.busy ? "Investigating" : isDemoMode ? "Demo" : liveConnected ? "Idle" : "Disconnected"}</span>
            </div>

            <button type="button" className="btn" onClick={() => setTab("evidence-intake")}>+ Add Files</button>
            <NotificationBell items={notifications} onClear={() => setNotifications([])} />

            <button type="button" className="btn btn-primary" disabled={state.busy} onClick={() => setLauncherOpen(true)}>
              {state.busy ? "Running…" : "Run Incident"}
            </button>
          </div>
        </header>

        {isDemoMode && <div className="card" role="status">DEMO MODE — simulated incidents, metrics, proof and external actions. Connect the local API for real execution.</div>}
        {(error || state.error) && <div className="notice-err">{error || state.error}</div>}

        {renderPanel()}
      </main>

      {launcherOpen && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Incident Launcher & API Connection">
          <div className="modal-card">
            <div className="card-head">
              <h2>Launch Incident / Connect Live API</h2>
              <button type="button" className="btn" onClick={() => setLauncherOpen(false)}>
                Close
              </button>
            </div>

            <div className="field">
              <label htmlFor="api-token">Local API Bearer Token (leave blank for Demo Mode)</label>
              <input
                id="api-token"
                type="password"
                placeholder="Optional — paste token from apps.public-api.serve"
                value={token}
                onChange={(e) => changeToken(e.target.value)}
                autoComplete="off"
              />
            </div>

            <div className="field">
              <label htmlFor="scenario-select">Seeded Incident Scenario</label>
              <select id="scenario-select" value={scenarioId} onChange={(e) => setScenarioId(e.target.value)}>
                {scenarios.map((sc) => (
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

            <div className="field"><label htmlFor="sandbox-mode">Verification sandbox</label><select id="sandbox-mode" value={sandbox} onChange={e=>setSandbox(e.target.value)}><option value="auto">Auto</option><option value="docker">Require Docker</option><option value="local">Local fixture</option></select></div>
            <div className="check-row">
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

            <div className="actions" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="btn" disabled={state.busy} onClick={() => { setLauncherOpen(false); void runBenchmark(); }}>
                Run Benchmark
              </button>
              <button type="button" className="btn btn-break" disabled={!canRun} onClick={() => void breakAndRun()}>
                Run Controlled Incident
              </button>
            </div>
          </div>
        </div>
      )}

      <ToastStack toasts={toasts} onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))} />
    </div>
  );
}
