"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { EvidenceIntake, RepositoryScanner, MonitorControls } from "../components/operator-tools";
import Rehearsal from "../components/rehearsal";
import { demoTabs, mode, replayRequest, samples, useDemo } from "./demo";
import Diagnostics from "../components/diagnostics";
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
import type { ApiState, BenchmarkSummary, Incident, ScenarioInfo } from "./types";

const PAIR_KEY = "aegis.local.session";
const UNAVAILABLE = "Operator API unavailable. Showing saved recordings while reconnecting.";
const INVALID = "Session expired or token rejected. Connect with a current operator token.";

const NAV_ITEMS = [
  { id: "incident-war-room", label: "Command Center", title: "Incident Command Center" },
  { id: "monitor-controls", label: "Monitoring & Checks", title: "Monitoring & Process Checks" },
  { id: "live-observability", label: "Live Observability", title: "Live Observability" },
  { id: "ai-investigation-console", label: "AI Investigation", title: "AI Investigation" },
  { id: "remediation-workbench", label: "Remediation", title: "Remediation & Repair Viewer" },
  { id: "recovery-proof", label: "Recovery Proof", title: "Recovery Proof" },
  { id: "incident-memory", label: "Incident History", title: "Incident History" },
  { id: "approvals", label: "Approvals", title: "Approvals & Policy" },
  { id: "benchmark", label: "Benchmark", title: "Incident Benchmark" },
  { id: "rehearsal", label: "Demo Replay", title: "Verified demo replay" },
  { id: "evidence-intake", label: "Logs & Evidence", title: "Incident Evidence" },
  { id: "repository-scan", label: "Repository Scan", title: "Repository Scan" },
  { id: "diagnostics", label: "Crash Diagnostics", title: "Crash Diagnostics" },
  { id: "causal-graph-explorer", label: "Root Cause Graph", title: "Root Cause Graph" },
  { id: "admin-settings", label: "Settings", title: "Settings & Providers" },
] as const;

type TabId = (typeof NAV_ITEMS)[number]["id"];

export default function Home() {
  const [menuOpen, setMenuOpen] = useState(false);
  const [token, setToken] = useState("");
  const [draft, setDraft] = useState("");
  const [connecting, setConnecting] = useState(false);
  const [paired, setPaired] = useState(false);
  const initialized = useRef(false);
  const [tab, setTab] = useState<TabId>("incident-war-room");
  useEffect(()=>{setMenuOpen(false);window.scrollTo(0,0);},[tab]);
  const [launcherOpen, setLauncherOpen] = useState(false);

  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([]);
  const [scenarioId, setScenarioId] = useState("null-pointer-deploy");
  const [provider, setProvider] = useState("offline");
  const [sandbox, setSandbox] = useState("auto");
  const [consent, setConsent] = useState(false);
  const [simulateBadPatch, setSimulateBadPatch] = useState(false);
  const [simulateRollback, setSimulateRollback] = useState(false);

  const [repo, setRepo] = useState("");
  const [allowExternal, setAllowExternal] = useState(false);
  const [replayCandidate, setReplayCandidate] = useState(false);
  const [notifyN8n, setNotifyN8n] = useState(false);

  const [state, setState] = useState<ApiState>({
    busy: false,
    incident: null,
    error: null,
  });
  const [inspectedIncident, setInspectedIncident] = useState<Incident | null>(null);
  const [history, setHistory] = useState<Incident[] | null>(null);
  const [benchmark, setBenchmark] = useState<BenchmarkSummary | null>(null);
  const [providers, setProviders] = useState<Record<string, boolean> | null>(null);
  type ProofResult = { integrity?: Incident["proof_integrity"]; recomputed?: Incident["proof_recomputed"] };
  const [proofCheck, setProofCheck] = useState<(ProofResult & { incidentId: string }) | null>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [connectionError, setConnectionError] = useState("");
  const [metadataError, setMetadataError] = useState("");
  const session = useRef(0);
  const [error, setError] = useState("");

  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [toasts, setToasts] = useState<NotificationItem[]>([]);

  const wasBusyRef = useRef(false);
  const launcher = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!launcherOpen) return;
    const previous = document.activeElement;
    const panel = launcher.current;
    const focusable = () => Array.from(panel?.querySelectorAll<HTMLElement>(
      "button:enabled, input:enabled, select:enabled, a[href]"
    ) || []);
    focusable()[0]?.focus();
    const key = (event: KeyboardEvent) => {
      if (event.key === "Escape") { setDraft(""); setLauncherOpen(false); }
      if (event.key !== "Tab") return;
      const items = focusable();
      const first = items[0], last = items[items.length - 1];
      if (!panel?.contains(document.activeElement) || document.activeElement === (event.shiftKey ? first : last)) {
        event.preventDefault();
        (event.shiftKey ? last : first)?.focus();
      }
    };
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("keydown", key);
      if (previous instanceof HTMLElement) previous.focus();
    };
  }, [launcherOpen]);

  function preset(drill: "resolve" | "block" | "rollback") {
    setProvider("offline");
    setConsent(false);
    setSandbox("local");
    setRepo("");
    setAllowExternal(false);
    setReplayCandidate(false);
    setNotifyN8n(false);
    setScenarioId("null-pointer-deploy");
    setSimulateBadPatch(drill === "block");
    setSimulateRollback(drill === "rollback");
  }
  const [liveConnected, setLiveConnected] = useState(false);
  const demo = useDemo(!liveConnected);
  const activeTab = liveConnected || demoTabs.has(tab) ? tab : "incident-war-room";

  useEffect(() => {
    if (initialized.current || mode !== "local") return;
    initialized.current = true;
    const code = new URLSearchParams(window.location.hash.slice(1)).get("pair");
    if (code) {
      window.history.replaceState(window.history.state, "", window.location.pathname);
      setConnecting(true);
      void (async () => {
        try {
          const response = await fetch("/control/browser/pair", {
            method: "POST", headers: { "X-Aegis-Pair": code },
            cache: "no-store", signal: AbortSignal.timeout(10000)
          });
          if (!response.ok) throw Error(response.status === 401 ? INVALID : UNAVAILABLE);
          const { session: key } = await response.json();
          if (typeof key !== "string" || !key) throw Error("Invalid pairing response");
          try { sessionStorage.setItem(PAIR_KEY, key); } catch { /* memory only */ }
          setPaired(true);
          changeToken(key);
        } catch (e) {
          setConnectionError(e instanceof Error ? e.message : "Automatic connection failed");
        } finally { setConnecting(false); }
      })();
    } else {
      try {
        const key = sessionStorage.getItem(PAIR_KEY);
        if (key) { setPaired(true); changeToken(key); }
      } catch { /* private storage disabled */ }
    }
  }, []);

  function disconnect() {
    if (paired) void fetch("/control/browser/disconnect", {
      method: "POST", headers: { Authorization: "Bearer " + token }
    }).catch(() => {});
    try { sessionStorage.removeItem(PAIR_KEY); } catch {}
    setPaired(false);
    setDraft("");
    changeToken("");
    setConnectionError("");
  }

  function connectManual() {
    if (!draft.trim()) return;
    try { sessionStorage.removeItem(PAIR_KEY); } catch {}
    setPaired(false);
    setLauncherOpen(false);
    changeToken(draft.trim().replace(/^Bearer +/i, ""));
    setDraft("");
  }

  function changeToken(value: string) {
    if (value.trim() === token) return;
    session.current++;
    setConnectionError("");
    setMetadataError("");
    setReplayCandidate(false);
    setConsent(false);
    setAllowExternal(false);
    setNotifyN8n(false);
    setLiveConnected(false);
    setInspectedIncident(null);
    setProofCheck(null);
    setActionMessage("");
    setError("");
    setNotifications([]);
    setToasts([]);
    setToken(value.trim());
    setState({busy:false, incident:null, error:null});
    setHistory(null);
    setScenarios([]);
    setBenchmark(null);
    setProviders(null);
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
      const current = session.current;
      const response = await fetch("/control/" + path, {
        signal: AbortSignal.timeout(path === "state" ? 8000 : 240000),
        ...options,
        headers: {
          Authorization: "Bearer " + token,
          "Content-Type": "application/json",
          ...options.headers,
        },
        cache: "no-store",
      });
      if (!response.ok) {
        if (response.status === 401) throw Error(INVALID);
        if (path === "state" && response.status >= 500) throw Error(UNAVAILABLE);
        let detail = "";
        try {
          const body = (await response.json()) as { detail?: string };
          const message = Array.isArray(body.detail)
            ? body.detail.map((entry: {msg?:string}) => entry.msg).join(", ") : body.detail;
          detail = message ? ` (${message})` : "";
        } catch {
          // ignore non-json body
        }
        throw Error(`API returned ${response.status}${detail}`);
      }
      const result = (await response.json()) as T;
      if (current !== session.current) throw Error("Session changed");
      return result;
    },
    [token]
  );

  const loadMetadata = useCallback(async () => {
    if (!token.trim()) return;
    const current = session.current;
    const [sc, bm, hist, prov] = await Promise.allSettled([
      request<ScenarioInfo[]>("scenarios"),
      request<BenchmarkSummary & { error?: string }>("benchmark"),
      request<Incident[]>("history"),
      request<Record<string, boolean>>("ai/providers"),
    ]);
    if (session.current !== current) return;
    if (sc.status === "fulfilled") setScenarios(sc.value);
    if (bm.status === "fulfilled") setBenchmark(bm.value);
    if (hist.status === "fulfilled") setHistory(hist.value);
    if (prov.status === "fulfilled") setProviders(prov.value);
    const failed = [sc, bm, hist, prov].find(item => item.status === "rejected");
    setMetadataError(failed?.status === "rejected" ? String(failed.reason) :
      bm.status === "fulfilled" ? bm.value.error || "" : "");
  }, [token, request]);

  useEffect(() => {
    if (!token.trim()) return;
    let stopped = false;
    let connected = false;
    let failures = 0;
    let timer: ReturnType<typeof setTimeout>;
    async function tick() {
      try {
        const s = await request<ApiState>("state");
        if (!stopped) {
          if (!connected) void loadMetadata();
          connected = true;
          failures = 0;
          setState(s);
          setLiveConnected(true);
          setConnectionError("");
        }
      } catch (e) {
        connected = false;
        failures++;
        if (!stopped && e instanceof Error && e.message === INVALID) {
          changeToken("");
          setConnectionError(INVALID);
          return;
        }
        if (!stopped) { setLiveConnected(false); setConnectionError(e instanceof Error && e.message === INVALID ? INVALID : UNAVAILABLE); }
      }
      if (!stopped) timer = setTimeout(tick, failures ? Math.min(30000, 2000 * failures) : mode === "hosted" ? 3000 : 1000);
    }
    void tick();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [token, request, loadMetadata]);

  useEffect(() => {
    if (wasBusyRef.current && !state.busy && token.trim()) {
      void loadMetadata();
    }
    wasBusyRef.current = state.busy;
  }, [state.busy, token, loadMetadata]);

  async function breakAndRun() {
    setError("");
    const target = scenarioId;
    setLauncherOpen(false);
    setProofCheck(null);
    setActionMessage("");
    setInspectedIncident(null);

    if (!liveConnected) return;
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
          replay_candidate: replayCandidate,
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
    setError("");
    if (!liveConnected) return;
    try {
      await request("benchmark", { method: "POST" });
      setState(await request<ApiState>("state"));
      setTab("benchmark");
    } catch (e) {
      setError(String(e));
    }
  }

  async function loadHistory() {
    setError("");
    if (!liveConnected) return;
    try {
      setHistory(await request<Incident[]>("history"));
    } catch (e) {
      setError(String(e));
    }
  }

  async function verifyProof() {
    setError("");
    if (!incident) return;
    if (!liveConnected) return;
    try {
      const check = await request<ProofResult>(`proofs/${encodeURIComponent(incident.id)}`);
      setProofCheck({...check, incidentId:incident.id});
    } catch (e) {
      setError(String(e));
    }
  }

  async function planPrForIncident(targetRepo: string) {
    setError("");
    if (!incident) return;
    if (!liveConnected) return;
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
    setError("");
    if (!incident) return;
    if (!liveConnected) return;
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
    if (!liveConnected) return;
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

  const recorded = !liveConnected ? demo.run : state.busy ? state.incident : inspectedIncident || state.incident;
  const incident = liveConnected && recorded && proofCheck?.incidentId === recorded.id
    ? { ...recorded, proof_integrity: proofCheck.integrity, proof_recomputed: proofCheck.recomputed }
    : recorded;
  useEffect(() => { setProofCheck(null); }, [incident?.id]);
  const isCloud = ["gemini", "gemini-alt"].includes(provider);
  const canRun = !connecting && !draft.trim() && liveConnected && scenarios.length > 0 && !state.busy && !(isCloud && !consent);
  const activeNav = NAV_ITEMS.find((n) => n.id === activeTab) || NAV_ITEMS[0];

  const activeMetrics = {
    baseline: incident?.baseline,
    failure: incident?.alert_windows?.[1] || incident?.alert_windows?.[0],
    recovery: incident?.recovery,
    rollback: incident?.rollback,
  };

  function renderPanel() {
    switch (activeTab) {
      case "evidence-intake": return <EvidenceIntake key={session.current} request={request} connected={liveConnected} />;
      case "rehearsal": return <Rehearsal request={liveConnected ? request : replayRequest} bundled={!liveConnected}/>;
      case "diagnostics": return <Diagnostics key={session.current} request={request} connected={liveConnected} />;
      case "repository-scan": return <RepositoryScanner key={session.current} request={request} connected={liveConnected} />;
      case "monitor-controls": return <MonitorControls key={session.current} request={request} connected={liveConnected} incident={incident} />;
      case "incident-war-room":
        return (
          <WarRoomView
            incident={incident}
            scenarios={scenarios}
            selectedScenarioId={scenarioId}
            onSelectScenario={(id) => setScenarioId(id)}
            busy={liveConnected && state.busy}
          />
        );
      case "live-observability":
        return <ObservabilityView data={activeMetrics} incident={incident} />;
      case "causal-graph-explorer":
        return <CausalGraphView incident={incident} />;
      case "ai-investigation-console":
        return <AIConsoleView incident={incident} />;
      case "remediation-workbench":
        return <RemediationView readOnly={!liveConnected} incident={incident} onOpenApprovals={() => setTab("approvals")} />;
      case "approvals":
        return (
          <ApprovalsView
            incident={incident}
            repo={repo}
            onRepoChange={setRepo}
            canAct={Boolean(incident && !state.busy && liveConnected)}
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
            proofCheck={liveConnected ? proofCheck : null}
            onVerifyProof={verifyProof}
            canVerify={Boolean(incident && !state.busy && liveConnected)}
          />
        );
      case "benchmark":
        return (
          <BenchmarkView
            benchmark={benchmark}
            busy={liveConnected && state.busy}
            canRun={!state.busy && liveConnected}
            onRunBenchmark={runBenchmark}
            onRunScenario={(id) => {
              preset("resolve");
              setScenarioId(id);
              setLauncherOpen(true);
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
          <SettingsView key={session.current} request={request}
            providers={providers}
            provider={provider}
            consent={consent}
            repo={repo}
            onRepoChange={setRepo}
            replayCandidate={replayCandidate}
            onReplayCandidateChange={setReplayCandidate}
            notifyN8n={notifyN8n}
            onNotifyN8nChange={setNotifyN8n}
            allowExternal={allowExternal}
            onAllowExternalChange={setAllowExternal}
            onRefreshProviders={loadMetadata}
            canRefresh={liveConnected}
          />
        );
      default:
        return null;
    }
  }

  return (
    <div className="shell">
      <aside className={menuOpen?"sidebar expanded":"sidebar"}>
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 2 3 6v6q0 6 9 10 9-4 9-10V6Z M6 12h3l2-4 2 8 2-4h3"/>
            </svg>
          </div>
          <div>
            <div className="brand-title">AEGIS OMEGA</div>
          </div>
          <button className="btn menu-toggle" aria-expanded={menuOpen} aria-controls="workspace-nav" onClick={()=>setMenuOpen(v=>!v)}>{menuOpen?"Close menu":"Menu"}</button>
        </div>

        <nav id="workspace-nav" className="nav-list" aria-label="Command Center Navigation">
          {NAV_ITEMS.map((item,index) => !liveConnected && !demoTabs.has(item.id) ? null : (
            <button
              key={item.id}
              type="button"
              className={`nav-item ${activeTab === item.id ? "active" : ""}`} aria-current={activeTab===item.id?"page":undefined}
              onClick={() => {setTab(item.id);setMenuOpen(false);}}
            >
              <svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
                <path d={[
                  "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
                  "M2 12h5l3-8 4 16 3-8h5","M3 4v16h18 M6 15l5-6 4 3 6-8",
                  "M10 3a7 7 0 1 0 .01 0 M15 15l6 6 M7 10h6 M10 7v6",
                  "M8 5l-6 7 6 7 M16 5l6 7-6 7 M14 3l-4 18",
                  "M12 2 3 6v6q0 6 9 10 9-4 9-10V6Z M8 12l3 3 5-6",
                  "M3 10a9 9 0 1 1 2 8 M3 4v6h6 M12 7v6l3 2",
                  "M5 3h14v18H5z M8 12l3 3 5-6","M4 20V9h3v11z M11 20V3h3v17z M18 20v-7h3v7z",
                  "M12 2a10 10 0 1 0 .01 0 M10 8l6 4-6 4z",
                  "M5 2h10l4 4v16H5z M8 10h8 M8 14h8 M8 18h5",
                  "M2 6h8l2 3h10v11H2z M7 13h10","M4 4h16v16H4z M8 9h8 M8 13h5 M8 16h2",
                  "M9 2h6v6H9z M2 16h6v6H2z M16 16h6v6h-6z M12 8v4H5v4 M12 12h7v4",
                  "M3 6h5m4 0h9 M3 18h10m4 0h4 M8 4h4v4H8z M13 16h4v4h-4z"
                ][index]}/>
              </svg>
              <span>{item.label}</span>
            </button>
          ))}
        </nav>

        <div className="sidebar-foot">
          <div className="agent-card">
            <div className="agent-head">
              <span>{liveConnected ? "LIVE API" : "RECORDED DEMO"}</span>
              <span className={`dot ${!liveConnected ? "busy" : state.busy ? "busy" : "ok"}`} />
            </div>
            {!liveConnected ? <div className="stat-row"><span>Saved incidents</span><strong>{samples.length}</strong></div> : <> <div className="stat-row">
              <span>Pass Rate</span>
              <strong>{benchmark?.fix_pass_rate_pct != null ? `${benchmark.fix_pass_rate_pct}%` : "—"}</strong>
            </div>
            <div className="stat-row">
              <span>Mean recovery</span>
              <strong>{benchmark?.mean_resolution_seconds != null ? `${benchmark.mean_resolution_seconds}s` : "—"}</strong>
            </div>
            <div className="stat-row">
              <span>Runs</span>
              <strong>{history ? history.length : "—"}</strong>
            </div></>}
          </div>
        </div>
      </aside>

      <main className="content">
        <header className="topbar">
          <h1 className="page-title">{activeNav.title}</h1>

          <div className="topbar-actions">
            {mode !== "demo" && <button type="button" className="btn" disabled={connecting} onClick={() => setLauncherOpen(true)}>
              {connecting ? "Connecting…" : liveConnected ? "Live API" : "Operator access"}
            </button>}
            <div className="status-indicator">
              <span className={`dot ${!liveConnected ? "busy" : state.busy ? "busy" : incident?.status === "ESCALATED" ? "err" : "ok"}`} />
              <span>{!liveConnected ? "Recorded demo" : state.busy ? "Investigating" : "Idle"}</span>
            </div>

            {liveConnected && <><button type="button" className="btn" disabled={!liveConnected} onClick={() => setTab("evidence-intake")}>+ Add Files</button>
            <NotificationBell items={notifications} onClear={() => setNotifications([])} />

            <button type="button" className="btn btn-primary" disabled={!liveConnected || state.busy} onClick={() => setLauncherOpen(true)}>
              {state.busy ? "Running…" : "Run Incident"}
            </button></>}
          </div>
        </header>

        {connectionError && <div className="notice-err" role="alert">{connectionError}</div>}
        {liveConnected && !connectionError && metadataError && <div className="notice-err" role="alert">{metadataError}</div>}
        {liveConnected && (error || state.error) && <div className="notice-err" role="alert">{error || state.error}
          {error && <button className="btn" onClick={() => setError("")}>Dismiss</button>}</div>}

        {!liveConnected && <section className="source-strip" aria-label="Recorded incident controls">
          <strong>Recorded demo · No live actions</strong>
          <span role="status">{demo.status}</span>
          {activeTab!=="rehearsal" && <label className="field">Incident
            <select value={demo.index} onChange={e=>demo.select(Number(e.target.value))}>
              {samples.map((r,i)=><option key={r.id} value={i}>{r.rollback?"Checkout rollback":r.scenario_title}</option>)}
            </select>
          </label>}
          {mode!=="demo" && <button className="btn" onClick={demo.refresh}>Recheck evidence</button>}
          <button className="btn btn-primary" onClick={()=>setTab(activeTab==="rehearsal"?"incident-war-room":"rehearsal")}>
            {activeTab==="rehearsal"?"Command Center":"Explore all seven runs"}
          </button>
        </section>}
        {incident && activeTab === "incident-war-room" && (
          <nav className="source-strip" aria-label="Review this incident">
            <strong>{incident.scenario_title || incident.id}</strong>
            <button className="btn" onClick={()=>setTab("ai-investigation-console")}>01 · Diagnosis</button>
            <button className="btn" onClick={()=>setTab("remediation-workbench")}>02 · Patch</button>
            <button className="btn" onClick={()=>setTab("recovery-proof")}>03 · Proof</button>
          </nav>
        )}
        {liveConnected && tab === "incident-war-room" && !incident ? (
          <section className="card intro">
            <small>LOCAL WORKSPACE · SYNTHETIC TRAFFIC</small>
            <h2>{state.busy ? "Collecting measurements…" : "From checkout failure to verified recovery"}</h2>
            <p>Start a controlled run against the bundled service. AEGIS sends HTTP requests, injects a missing field and checks the repair against a separate contract.</p>
            <div className="walkthrough">{[
              ["01","Detect","Compare two windows of failing requests."],
              ["02","Repair","Inspect the cause, patch source and test results."],
              ["03","Verify","Check the canary and recompute the saved proof."]
            ].map(([n,title,body])=><div key={n}><small>{n}</small><h3>{title}</h3><p>{body}</p></div>)}</div>
            <div className="actions"><button className="btn btn-primary" disabled={state.busy} onClick={()=>{preset("resolve");setLauncherOpen(true);}}>Configure checkout run</button>
            <button className="btn" onClick={()=>setTab("rehearsal")}>Explore recorded runs →</button></div>
          </section>
        ) : renderPanel()}
      </main>

      {launcherOpen && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Incident Launcher & API Connection">
          <div ref={launcher} className="modal-card">
            <div className="card-head">
              <h2>{liveConnected ? "Run a controlled incident" : "Operator access"}</h2>
              <button type="button" className="btn" onClick={() => { setDraft(""); setLauncherOpen(false); }}>
                Close
              </button>
            </div>

            <div className="field">
              <div role="status">{liveConnected ? "The API runs synthetic traffic on the backend. Offline mode uses a known repair. Select a configured model to request an AI patch." :
                connecting || (token && !connectionError) ? "Checking the local API…" :
                mode==="hosted" ? "Use the private token from the backend environment. It stays in memory for this tab." : "For automatic connection, run python start.py. For a separately started API, paste its terminal token below."}</div>
              {connectionError && <div className="notice-err" role="alert">{connectionError}</div>}
              {!liveConnected && !connecting && <><label htmlFor="api-token">Operator bearer token</label>
              <input
                id="api-token"
                type="password"
                placeholder="Paste operator token"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter") connectManual(); }}
                autoComplete="off"
              />
              <button type="button" className="btn btn-primary" disabled={!draft.trim()} onClick={connectManual}>Connect</button></>}
              {token && <button type="button" className="btn" onClick={disconnect}>Disconnect</button>}
            </div>

            {liveConnected && <>
            <fieldset className="drills">
              <legend>Checkout rehearsal</legend>
              <p>Presets use local fixtures and turn off external actions. Review settings before starting.</p>
              <div>{(["resolve","block","rollback"] as const).map((drill,i) =>
                <button type="button" key={drill} onClick={() => preset(drill)}>
                  <small>0{i+1}</small>{["Recover","Block patch","Roll back"][i]}
                </button>)}</div>
              <p role="status">{simulateBadPatch ? "Expected outcome · Contract rejects the patch" :
                simulateRollback ? "Expected outcome · Reject the canary and check restoration" :
                "Expected outcome · Verify the candidate against the reference"}</p>
            </fieldset>
            <div className="field">
              <label htmlFor="scenario-select">Seeded Incident Scenario</label>
              <select id="scenario-select" value={scenarioId} onChange={(e) => setScenarioId(e.target.value)}>
                {scenarios.map((sc) => (
                  <option key={sc.id} value={sc.id}>
                    {sc.title} · {sc.service}
                  </option>
                ))}
              </select>
            </div>

            <small className="run-summary">{scenarios.find(s=>s.id===scenarioId)?.service} · {provider} · {sandbox} verification · {allowExternal || consent ? "External access enabled" : "Local only"}</small>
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
                  <option key={p} value={p} disabled={providers?.[p]===false}>
                    {p}{providers?.[p]===false ? " (not configured)" : ""}
                  </option>
                ))}
              </select>
            </div>

            {provider !== "offline" && <small className="muted">
              The model proposes a diff. Only the approved fixture can run on this host.
              Other patches stop for manual review.
            </small>}
            <div className="field"><label htmlFor="sandbox-mode">Verification sandbox</label><select id="sandbox-mode" value={sandbox} onChange={e=>setSandbox(e.target.value)}><option value="auto">Auto</option><option value="docker">Require Docker</option><option value="local">Local fixture</option></select></div>
            <div className="check-row">
              <label>
                <input type="checkbox" checked={simulateBadPatch} onChange={(e) => {setSimulateBadPatch(e.target.checked); setSimulateRollback(false);}} />
                Simulate bad patch (blocks at contract gate)
              </label>
              <label>
                <input type="checkbox" checked={simulateRollback} onChange={(e) => {setSimulateRollback(e.target.checked); setSimulateBadPatch(false);}} />
                Simulate post-deploy fault (triggers auto-rollback)
              </label>
              {provider !== "offline" && (
                <label>
                  <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
                  Allow cloud AI to inspect redacted evidence, the issue and bundled source code
                </label>
              )}
            </div>

            <div className="actions" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="btn" disabled={!liveConnected || state.busy} onClick={() => { setLauncherOpen(false); void runBenchmark(); }}>
                Run offline benchmark
              </button>
              <button type="button" className="btn btn-break" disabled={!canRun} onClick={() => void breakAndRun()}>
                Run Controlled Incident
              </button>
            </div>
            </>}
          </div>
        </div>
      )}

      <ToastStack toasts={toasts} onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))} />
    </div>
  );
}
