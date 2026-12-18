"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { EvidenceIntake, RepositoryScanner, MonitorControls } from "../components/operator-tools";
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
import { outcome, recoveryVerified } from "../components/outcome";
import { NotificationBell, ToastStack, type NotificationItem } from "../components/notifications";
import type { ApiState, BenchmarkSummary, Incident, ScenarioInfo, VerificationOptions } from "./types";

import { hosted, remote, usePublicWorkspace } from "./public-workspace";
import PublicLauncher from "../components/public-launcher";

const PAIR_KEY = "aegis.local.session";
const UNAVAILABLE = remote ? "Hosted API unavailable. Retrying." : "Local API unavailable. Keep the launcher running. The dashboard will retry.";
const INVALID = remote ? "Owner token rejected. Check your token or disconnect to return to the operator workspace." : "Session expired or token rejected. Restart the launcher after stopping the old server, or paste the current API token.";

const PROVIDER_LABELS: Record<string,string> = {
  offline: "Offline · Analyze requests and rewrite source",
  auto: "Auto",
  local: "Local",
  ollama: "Ollama",
  "docker-model": "Docker Model Runner",
};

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
  { id: "evidence-intake", label: "Logs & Evidence", title: "Incident Evidence" },
  { id: "repository-scan", label: "Repository Scan", title: "Repository Scan" },
  { id: "diagnostics", label: "Crash Diagnostics", title: "Crash Diagnostics" },
  { id: "causal-graph-explorer", label: "Root Cause Graph", title: "Root Cause Graph" },
  { id: "admin-settings", label: "Settings", title: "Settings & Providers" },
] as const;

type TabId = (typeof NAV_ITEMS)[number]["id"];

export default function Home() {
  const [token, setToken] = useState("");
  const [draft, setDraft] = useState("");
  const [connecting, setConnecting] = useState(false);
  const [paired, setPaired] = useState(false);
  const initialized = useRef(false);
  const [tab, setTab] = useState<TabId>("incident-war-room");
  const [launcherOpen, setLauncherOpen] = useState(false);

  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([]);
  const [scenarioId, setScenarioId] = useState("null-pointer-deploy");
  const [provider, setProvider] = useState(hosted ? "auto" : "offline");
  const [options, setOptions] = useState<VerificationOptions | null>(null);
  const [reconnect, setReconnect] = useState(0);
  const [inventory,setInventory] = useState<Record<string,{state:string;model?:string}>>({});
  const [sandbox, setSandbox] = useState("auto");
  const [drill, setDrill] = useState<"none" | "bad-patch" | "rollback" | "strict">("none");
  const simulateBadPatch = drill === "bad-patch";
  const simulateRollback = drill === "rollback";

  const [repo, setRepo] = useState("");
  const [navOpen, setNavOpen] = useState(false);
  const [allowExternal, setAllowExternal] = useState(false);
  const [replayCandidate, setReplayCandidate] = useState(false);
  const [notifyN8n, setNotifyN8n] = useState(false);

  const [privateState, setState] = useState<ApiState>({
    busy: false,
    incident: null,
    error: null,
  });
  const [owner, setOwner] = useState(false);
  const [ownerForm, setOwnerForm] = useState(false);
  const judge = hosted && !owner;
  const visitor = remote && !hosted && !token;
  const workspace = usePublicWorkspace(visitor);
  const state = visitor ? workspace.state : privateState;
  const [publicLauncher, setPublicLauncher] = useState(false);
  const [inspectedIncident, setInspectedIncident] = useState<Incident | null>(null);
  const [history, setHistory] = useState<Incident[] | null>(null);
  const [benchmark, setBenchmark] = useState<BenchmarkSummary | null>(null);
  const [providers, setProviders] = useState<Record<string, boolean> | null>(null);
  type ProofResult = { integrity?: Incident["proof_integrity"]; recomputed?: Incident["proof_recomputed"] };
  const [proofCheck, setProofCheck] = useState<(ProofResult & { incidentId: string }) | null>(null);
  const [reviewSession, setReviewSession] = useState<{token:string; digest:string} | null>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [connectionError, setConnectionError] = useState("");
  const [metadataError, setMetadataError] = useState("");
  const session = useRef(0);
  const bootstrapped = useRef(false);
  const jobEpoch = useRef(0);
  const submitting = useRef(false);
  const [error, setError] = useState("");

  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [toasts, setToasts] = useState<NotificationItem[]>([]);

  const wasBusyRef = useRef(false);
  const lastReported = useRef("");
  const [liveConnected, setLiveConnected] = useState(false);

  useEffect(() => {
    if (!judge || token) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function join() {
      try {
        const response = await fetch("/control/operator/session", {
          method: "POST", cache: "no-store", credentials: "omit",
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(65000)])
        });
        if (!response.ok) throw Error(UNAVAILABLE);
        const data = await response.json();
        if (data.scope !== "operator" || typeof data.session !== "string" || !data.session) throw Error(UNAVAILABLE);
        if (!controller.signal.aborted) {
          changeToken(data.session);
          if (data.scenarios?.length && data.providers && data.options) {
            bootstrapped.current = true;
            setProviders(data.providers);
            setOptions(data.options);
            setScenarios(data.scenarios);
            setHistory([]);
            setLiveConnected(true);
          }
        }
      } catch {
        if (!controller.signal.aborted) {
          setConnectionError("The worker is still starting. Retrying automatically…");
          timer = setTimeout(join, 4000);
        }
      }
    }
    void join();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [judge, token, reconnect]);

  useEffect(() => {
    if (remote || initialized.current) return;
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
    setOwner(false);
    setOwnerForm(false);
    setLauncherOpen(false);
    setDraft("");
    changeToken("");
    setConnectionError("");
  }

  function connectManual() {
    if (!draft.trim()) return;
    try { sessionStorage.removeItem(PAIR_KEY); } catch {}
    setPaired(false);
    setOwner(hosted);
    setOwnerForm(false);
    setLauncherOpen(false);
    changeToken(draft.trim().replace(/^Bearer +/i, ""));
    setDraft("");
  }

  function changeToken(value: string) {
    if (value.trim() === token) return;
    session.current++;
    jobEpoch.current++;
    submitting.current = false;
    bootstrapped.current = false;
    setConnectionError("");
    setMetadataError("");
    lastReported.current = "";
    setDrill("none");
    setRepo("");
    setSandbox("auto");
    setReplayCandidate(false);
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
    setProviders(null); setOptions(null); setInventory({}); setProvider(hosted ? "auto" : "offline");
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

  useEffect(() => {
    const run = state.incident;
    if ((!liveConnected && !visitor) || state.busy || !run?.finished_at || lastReported.current === run.id) return;
    lastReported.current = run.id;
    setToasts([]);
    if (recoveryVerified(run)) {
      const source = run.repair?.model_generated ? run.repair.patch_provider : "local repair";
      pushNotification("Recovered", `${run.service} · ${source} · Contract and recovery checks passed.`);
    } else {
      pushNotification(outcome(run), `${run.service} · Review the recorded recovery checks.`, "warn");
    }
  }, [liveConnected, visitor, state, pushNotification]);

  const request = useCallback(
    async <T,>(path: string, options: RequestInit = {}): Promise<T> => {
      const current = session.current;
      const response = await fetch("/control/" + (judge ? "operator/" : "") + path, {
        signal: AbortSignal.timeout(path === "state" ? (judge ? 20000 : 8000) : 240000),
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
    [token, judge]
  );

  const loadMetadata = useCallback(async () => {
    if (!token.trim()) return;
    const current = session.current;
    void request<VerificationOptions>("verification/options").then(value=>{
      if (session.current===current) setOptions(value);
    }).catch(()=>{});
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
    let delay = 1200;
    let timer: ReturnType<typeof setTimeout>;
    async function tick() {
      const epoch = jobEpoch.current;
      if (submitting.current) {
        timer = setTimeout(tick, 800);
        return;
      }
      try {
        const s = await request<ApiState>("state");
        if (!stopped && epoch === jobEpoch.current) {
          if (!connected && !bootstrapped.current) void loadMetadata();
          bootstrapped.current = false;
          failures = 0;
          delay = s.busy ? 1200 : 4000;
          connected = true;
          setState(s);
          setLiveConnected(true);
          setConnectionError("");
        }
      } catch (e) {
        if (stopped || epoch !== jobEpoch.current) return;
        connected = false;
        if (!stopped && judge && e instanceof Error && e.message === INVALID) {
          changeToken("");
          return;
        }
        if (!stopped) {
          failures++;
          delay = Math.min(12000, 1500 * failures);
          if (!judge || failures >= 2) {
            setLiveConnected(false);
            setConnectionError(judge ? "Connection interrupted. Reconnecting to the same session…" :
              e instanceof Error && e.message === INVALID ? INVALID : UNAVAILABLE);
          }
        }
      }
      if (!stopped) timer = setTimeout(tick, document.hidden ? 15000 : delay);
    }
    void tick();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [token, judge, request, loadMetadata, reconnect]);

  useEffect(() => {
    if (wasBusyRef.current && !state.busy && token.trim()) {
      void loadMetadata();
    }
    wasBusyRef.current = state.busy;
  }, [state.busy, token, loadMetadata]);

  useEffect(()=>{
    if (!launcherOpen || !liveConnected || !providers?.[provider] || !["ollama","docker-model"].includes(provider)) return;
    let active=true;
    setInventory({});
    void request<typeof inventory>("ai/local-inventory").then(data=>{if(active)setInventory(data)}).catch(()=>{});
    return ()=>{active=false};
  },[launcherOpen,liveConnected,provider,providers,request]);
  // Closing the launcher ends any opt-in drill. It cannot affect the next incident.
  useEffect(() => {
    if (!launcherOpen) setDrill("none");
  }, [launcherOpen]);

  function publicRun(target:string, mode="none") {
    setPublicLauncher(false);
    setInspectedIncident(null);
    setProofCheck(null);
    setError("");
    setTab("incident-war-room");
    pushNotification("Incident requested", target + " · Synthetic service", "warn");
    void workspace.start(target, mode);
  }

  // A slow response to an earlier poll must never make Start clickable again.
  async function startJob(path: "benchmark" | "incidents/run", payload: object, accepted: () => void) {
    if (!liveConnected || submitting.current || state.busy) return;
    const epoch = ++jobEpoch.current;
    submitting.current = true;
    setState({busy:true, incident:null, error:null});
    try {
      await request(path, {
        method: "POST", body: JSON.stringify(payload),
        headers: judge ? {"Idempotency-Key": crypto.randomUUID()} : {},
      });
      if (jobEpoch.current === epoch) accepted();
    } catch (e) {
      if (jobEpoch.current !== epoch) return;
      setState(privateState);
      setError(String(e));
    } finally {
      if (jobEpoch.current === epoch) {
        submitting.current = false;
        // Refresh immediately after a successful submission or an ambiguous response.
        setReconnect(n => n+1);
      }
    }
  }

  async function breakAndRun(overrideScenario?: string, localRetry=false) {
    setError("");
    const target = overrideScenario || scenarioId;
    setLauncherOpen(false);
    setProofCheck(null);
    setActionMessage("");
    setInspectedIncident(null);

    await startJob("incidents/run", localRetry ? {
          // Hosted one-click runs prefer the live verifier. Retries preserve the original sandbox.
          scenario_id: target,
          provider: judge && !incident ? "auto" : "offline",
          sandbox: judge && !incident ? (options?.docker.ready ? "docker" : "auto")
            : incident?.recovery_plan?.sandbox || (incident ? sandbox : "local"),
          consent_external:false, allow_external:false
        } : {
          scenario_id: target,
          provider,
          sandbox,
          allow_fixture_fallback: drill !== "strict" && !simulateBadPatch && provider !== "offline",
          consent_external: false,
          simulate_bad_patch: simulateBadPatch,
          simulate_rollback: simulateRollback,
          repo: judge ? null : repo.trim() || null,
          replay_candidate: !judge && replayCandidate,
          allow_external: !judge && allowExternal,
          notify_n8n: !judge && notifyN8n,
        }, () => {
      pushNotification("Live Incident Started", `Triggered ${target} on the connected API.`, "warn");
      setTab("incident-war-room");
    });
  }

  async function runBenchmark(mode: "offline" | "ollama") {
    setError("");
    await startJob("benchmark", {provider:mode}, () => setTab("benchmark"));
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
    if (!incident || (!liveConnected && !visitor)) return;
    const current = session.current;
    try {
      const check = visitor ? await workspace.verify(incident.id) : await request<ProofResult>(`proofs/${encodeURIComponent(incident.id)}`);
      if (current !== session.current) return;
      setProofCheck({...check, incidentId:incident.id});
      setHistory(rows => rows?.map(row => row.id === incident.id
        ? {...row, proof_integrity:check.integrity, proof_recomputed:check.recomputed} : row) ?? null);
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
      setReviewSession(null);
      const res = await request<{ plan: { approval_sha256: string }; incident: Incident; review_token: string }>(
        `incidents/${encodeURIComponent(incident.id)}/pr/plan`,
        { method: "POST", body: JSON.stringify({ repo: targetRepo }) }
      );
      if (inspectedIncident) setInspectedIncident(res.incident);
      else setState((prev) => ({ ...prev, incident: res.incident }));
      setReviewSession({token:res.review_token, digest:res.plan.approval_sha256});
      setActionMessage(`PR plan ready (approval SHA-256: ${res.plan.approval_sha256.slice(0, 16)}...)`);
      setError("");
    } catch (e) {
      setError(String(e));
    }
  }

  async function publishPrForIncident(targetRepo: string, approveSha256: string, consentExternal: boolean, confirmation: string) {
    setError("");
    if (!incident) return;
    if (!liveConnected) return;
    try {
      setActionMessage("");
      if (!reviewSession || approveSha256 !== reviewSession.digest) throw Error("Generate a fresh review plan");
      setReviewSession(null);
      const res = await request<{ receipt: { url?: string; status: string }; incident: Incident }>(
        `incidents/${encodeURIComponent(incident.id)}/pr`,
        {
          method: "POST",
          body: JSON.stringify({ repo: targetRepo, approve_sha256: approveSha256, allow_external: consentExternal, confirmation, review_token: reviewSession.token }),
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

  const recorded = state.busy ? state.incident : inspectedIncident || state.incident;
  const incident = recorded && proofCheck?.incidentId === recorded.id
    ? { ...recorded, proof_integrity: proofCheck.integrity, proof_recomputed: proofCheck.recomputed }
    : recorded;
  useEffect(() => { setProofCheck(null); }, [incident?.id]);
  const status = outcome(incident, state.busy);
  const recordedView = visitor && incident && workspace.isSaved(incident.id);
  const native = (p:string) => p === "local" ? Boolean(providers?.ollama || providers?.["docker-model"]) : !!providers?.[p];
  const ciReady = options?.checks?.docker?.scenarios.includes(scenarioId) === true && !simulateBadPatch;
  const model = provider==="ollama" || provider==="docker-model";
  const canRun = ((drill !== "strict" && !model) || native(provider)) && (sandbox!=="docker" || !!options?.docker.ready)
    && (sandbox!=="docker-ci" || ciReady) && !connecting && !draft.trim() && liveConnected && scenarios.length > 0 && !state.busy;
  const activeNav = NAV_ITEMS.find((n) => n.id === tab) || NAV_ITEMS[0];

  const activeMetrics = {
    baseline: incident?.baseline,
    failure: incident?.alert_windows?.[1] || incident?.alert_windows?.[0],
    recovery: incident?.recovery,
    rollback: incident?.rollback,
  };

  function renderPanel() {
    if (visitor && ["monitor-controls","evidence-intake","repository-scan","diagnostics","admin-settings","approvals","benchmark"].includes(tab)) {
      return <section className="card intro">
        <h2>{activeNav.title}</h2>
        <p>Connect as an operator to use this tool. Public runs use isolated synthetic services and bounded source rewrites.</p>
        <div className="actions">
          {hosted && <button className="btn btn-primary" onClick={()=>setLauncherOpen(true)}>Operator access</button>}
          <button className="btn" onClick={()=>setTab("incident-war-room")}>Back to Command Center</button>
        </div>
      </section>;
    }
    switch (tab) {
      case "evidence-intake": return <EvidenceIntake providers={providers} key={session.current} request={request} connected={liveConnected} />;
      case "diagnostics": return <Diagnostics key={session.current} request={request} connected={liveConnected} />;
      case "repository-scan": return <RepositoryScanner providers={providers} key={session.current} request={request} connected={liveConnected} />;
      case "monitor-controls": return <MonitorControls key={session.current} request={request} connected={liveConnected} incident={incident} />;
      case "incident-war-room":
        return (
          <WarRoomView
            incident={incident}
            retryLocal={incident?.scenario_id && !state.busy && (liveConnected || visitor && hosted) ? ()=>visitor ? publicRun(incident.scenario_id!) : void breakAndRun(incident.scenario_id,true) : undefined}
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
            canAct={Boolean(incident && !state.busy && liveConnected && !judge)}
            sessionDigest={reviewSession?.digest}
            onPlanPr={planPrForIncident}
            onPublishPr={publishPrForIncident}
            onNotify={notifyForIncident}
            actionMessage={judge ? "External actions are reserved for the project owner. This session can review the recovery." : actionMessage}
          />
        );
      case "recovery-proof":
        return (
          <RecoveryProofView
            incident={incident}
            proofCheck={proofCheck}
            onVerifyProof={verifyProof}
            canVerify={Boolean(incident && !state.busy && (liveConnected || (visitor && hosted)))}
          />
        );
      case "benchmark":
        return (
          <BenchmarkView
            benchmark={benchmark}
            liveOllama={!!providers?.ollama}
            progress={state.benchmark_progress}
            busy={state.busy}
            canRun={!state.busy && liveConnected}
            onRunBenchmark={runBenchmark}
            onInspect={(id) => {
              const run = history?.find(item => item.id === id);
              if (!run) { setError("Run unavailable in recent history. Refresh Incident History."); return; }
              setInspectedIncident(run);
              setTab("recovery-proof");
            }}
          />
        );
      case "incident-memory":
        return (
          <HistoryView
            history={visitor ? workspace.history : history}
            onLoadHistory={loadHistory}
            onInspectIncident={(inc) => {
              setInspectedIncident(inc);
              setProofCheck(null);
              setTab("incident-war-room");
            }}
            canLoad={!visitor && !state.busy}
          />
        );
      case "admin-settings":
        return (
          <SettingsView key={session.current} request={request}
            onOwnerAccess={judge ? () => {setOwnerForm(true); setLauncherOpen(true);} : undefined}
            options={options}
            providers={providers}
            provider={provider}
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
      <aside className={navOpen ? "sidebar nav-open" : "sidebar"}>
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <polyline points="20 6 9 17 4 12" />
            </svg>
          </div>
          <div>
            <div className="brand-title">AEGIS OMEGA</div>
          </div>
          <button type="button" className="btn mobile-nav" aria-expanded={navOpen} aria-controls="main-nav"
            onClick={() => setNavOpen(value => !value)}>{navOpen ? "Close menu" : "Menu"}</button>
        </div>

        <nav id="main-nav" className="nav-list" aria-label="Command Center Navigation">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-item ${tab === item.id ? "active" : ""}`} aria-current={tab===item.id?"page":undefined}
              onClick={() => { setTab(item.id); setNavOpen(false); }}
            >
              <span className="nav-dot" aria-hidden="true" />
              <span>{item.label}</span>
            </button>
          ))}
        </nav>

        <div className="sidebar-foot">
          <div className="agent-card">
            <div className="agent-head">
              <span>{visitor ? recordedView ? "SAVED RUN" : "SYNTHETIC RUN" : liveConnected ? "LIVE API" : judge ? "CONNECTING…" : "API DISCONNECTED"}</span>
              <span className={`dot ${!liveConnected && !visitor ? judge ? "busy" : "err" : state.busy ? "busy" : "ok"}`} />
            </div>
            <div className="stat-row">
              <span>Contract pass rate</span>
              <strong>{benchmark?.fix_pass_rate_pct != null ? `${benchmark.fix_pass_rate_pct}%` : "—"}</strong>
            </div>
            <div className="stat-row">
              <span>Mean recovery time</span>
              <strong>{benchmark?.mean_resolution_seconds != null ? `${benchmark.mean_resolution_seconds}s` : "—"}</strong>
            </div>
            <div className="stat-row">
              <span>Runs</span>
              <strong>{visitor ? workspace.history.length : history ? history.length : "—"}</strong>
            </div>
          </div>
        </div>
      </aside>

      <main className="content">
        <header className="topbar">
          <h1 className="page-title">{activeNav.title}</h1>

          <div className="topbar-actions">
            <button type="button" className="btn" disabled={connecting || (visitor && !hosted)} onClick={() => setLauncherOpen(true)}>
              {visitor ? workspace.ready ? "Live API" : hosted ? "Operator access" : "Saved runs" : connecting || (judge && !liveConnected) ? "Connecting…" : liveConnected ? "Live API" : "Connect API"}
            </button>
            <div className="status-indicator">
              <span className={`dot ${!liveConnected && !visitor ? judge ? "busy" : "err" : state.busy ? "busy" : incident && !recoveryVerified(incident) ? "err" : "ok"}`} />
              <span>{state.benchmark_progress ? "Benchmark" : state.busy ? "Investigating" : liveConnected || visitor ? status : judge ? "Starting" : "Disconnected"}</span>
            </div>

            <button type="button" className="btn" disabled={!liveConnected && !hosted} onClick={() => { setTab("evidence-intake"); if (visitor) setLauncherOpen(true); }}>+ Add Files</button>
            <NotificationBell items={notifications} onClear={() => setNotifications([])} />

            <button type="button" className="btn btn-primary" disabled={(!liveConnected && !visitor && !judge) || state.busy} onClick={() => visitor ? setPublicLauncher(true) : setLauncherOpen(true)}>
              {state.busy ? "Running…" : "Run Incident"}
            </button>
          </div>
        </header>

        {judge && !liveConnected && <div className="saved-note" role="status">
          {connectionError || "Starting the hosted operator session…"}
          {connectionError && <button type="button" onClick={() => setReconnect(n=>n+1)}>Retry now</button>}
        </div>}
        {connectionError && !judge && <div className="notice-err" role="alert">{connectionError}</div>}
        {!connectionError && metadataError && <div className="notice-err" role="alert">{metadataError}</div>}
        {(error || state.error) && <div className="notice-err" role="alert">{error || state.error}
          {(error || visitor) && <button className="btn" onClick={() => {setError(""); if (visitor) workspace.dismissError();}}>Dismiss</button>}</div>}

        {visitor && recordedView && <div className="saved-note">Saved {incident.service} run · <button type="button" onClick={()=>setTab("incident-memory")}>Incident History</button></div>}
        {!liveConnected && !visitor && !judge ? (
          <section className="card intro" role="status">
            <small>AEGIS OMEGA / {remote ? "OPERATOR WORKSPACE" : "LOCAL WORKSPACE"}</small>
            <h2>{connecting || (token && !connectionError) ? "Connecting to the API…" : "Connect to your incident workspace"}</h2>
            <p>{remote ? "Enter the owner token, or disconnect to return to the operator workspace." : <>Start the project with <code>python start.py</code> and use the tab it opens. If your API is already running separately, connect with its token.</>}</p>
            <div><button className="btn btn-primary" disabled={connecting} onClick={()=>setLauncherOpen(true)}>Connect to backend</button></div>
          </section>
        ) : visitor && tab === "incident-war-room" && !incident ? (
          <section className="card intro" role="status">
            <h2>Collecting measurements…</h2>
            <p>Starting the selected synthetic service. The timeline will update as each check finishes.</p>
          </section>
        ) : tab === "incident-war-room" && !incident ? (
          <section className="card intro">
            <small>{remote ? "HOSTED" : "LOCAL"} SERVICES / SYNTHETIC TRAFFIC</small>
            <h2>{state.busy ? "Collecting measurements…" : "Trace a checkout failure from alert to recovery"}</h2>
            <p>Run the bundled checkout service, reproduce the missing quantity error and verify the local fix. No model or API key needed.</p>
            <div className="walkthrough">{[
              ["01","Detect","Compare two windows of failing requests."],
              ["02","Repair","Inspect the cause, patch source and test results."],
              ["03","Verify","Check the canary and recompute the saved proof."]
            ].map(([n,title,body])=><div key={n}><small>{n}</small><h3>{title}</h3><p>{body}</p></div>)}</div>
            <div className="actions">
            <button className="btn btn-primary" disabled={!liveConnected || state.busy} onClick={()=>void breakAndRun("null-pointer-deploy",true)}>Run checkout recovery</button>
            <button className="btn" onClick={()=>setTab("incident-memory")}>Open incident history</button></div>
          </section>
        ) : renderPanel()}
      </main>

      {visitor && publicLauncher && <PublicLauncher onClose={()=>setPublicLauncher(false)} onRun={publicRun}
        onInspect={()=>{setPublicLauncher(false);setTab("incident-memory");}} />}
      {launcherOpen && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Incident Launcher & API Connection">
          <div className="modal-card">
            <div className="card-head">
              <h2>{ownerForm ? "Owner access" : liveConnected || judge ? "Run a controlled incident" : remote ? "Owner access" : "Connect local API"}</h2>
              <button type="button" className="btn" onClick={() => { setDraft(""); setOwnerForm(false); setLauncherOpen(false); }}>
                Close
              </button>
            </div>

            <div className="field">
              <div role="status">{ownerForm ? "Owner access enables private history and external integrations. The token stays in memory for this tab." : judge ? liveConnected ? "Operator session · Synthetic services only. No API key required." : "Connecting to the hosted worker automatically…" : liveConnected ? "Offline uses the bundled repair. If a model is unavailable, AEGIS verifies the same local repair automatically." :
                remote ? "Use the private backend token for operator tools. It stays in memory for this tab." : connecting || (token && !connectionError) ? "Checking the local API…" :
                "For automatic connection, run python start.py. For a separately started API, paste its terminal token below."}</div>
              {connectionError && <div className={judge ? "muted" : "notice-err"} role="status">{connectionError}</div>}
              {(ownerForm || (!judge && !liveConnected && !connecting)) && <><label htmlFor="api-token">{remote ? "Owner bearer token" : "Local API bearer token"}</label>
              <input
                id="api-token"
                type="password"
                placeholder={remote ? "Paste owner token" : "Paste the token from the local API terminal"}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter") connectManual(); }}
                autoComplete="off"
              />
              <button type="button" className="btn btn-primary" disabled={!draft.trim()} onClick={connectManual}>Connect</button></>}
              {token && !judge && <button type="button" className="btn" onClick={disconnect}>Disconnect</button>}
            </div>

            {(liveConnected || judge) && !ownerForm && <>
            <div className="field">
              <label htmlFor="scenario-select">Seeded Incident Scenario</label>
              <select id="scenario-select" value={scenarioId} onChange={(e) => setScenarioId(e.target.value)}>
                {!scenarios.length && <option value={scenarioId}>Loading scenarios…</option>}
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
                  setDrill("none");
                }}
              >
                {Object.entries(PROVIDER_LABELS)
                  .map(([p,label]) => <option key={p} value={p}>{label}</option>)}
              </select>
            </div>

            {model && native(provider) && <small role="status">
              {inventory[provider] ? [inventory[provider].model,inventory[provider].state.replaceAll("_"," ")].filter(Boolean).join(" · ") : "Checking local model inventory…"}
            </small>}
            {hosted && !native("local") && (provider==="auto" || provider==="local") && <small>
              Live TF-IDF diagnosis against six failure patterns with a source rewrite.
            </small>}
            <div className="field">
              <label htmlFor="sandbox-mode">Verification sandbox</label>
              <select id="sandbox-mode" value={sandbox} onChange={e=>setSandbox(e.target.value)}>
                <option value="auto">Auto</option>
                <option value="local">Local interpreter</option>
                <option value="docker" disabled={!options?.docker.ready}>Require Docker</option>
                <option value="docker-ci" disabled={!ciReady}>Docker CI + live local check</option>
              </select>
            </div>
            {sandbox==="auto" && options && <small>{options.docker.ready
              ? options.docker.mode==="hosted" ? "Auto runs fresh contract tests on the Docker worker." : "Auto uses the local Docker engine."
              : "Auto uses the bounded interpreter. " + options.docker.message}</small>}
            {sandbox==="docker" && <small role="status">{options?.docker.message}</small>}
            {sandbox==="docker-ci" && <small role="status">{ciReady ?
              "Matches the baseline, patch and contract to a previous Docker run, then reruns the contract locally." :
              "This candidate has no matching Docker result. Choose Auto or Local interpreter."}</small>}

            <details className="drill-options" onToggle={e=>{if(!e.currentTarget.open)setDrill("none")}}>
              <summary>Optional failure drills{drill!=="none" ? " · Active for this run" : ""}</summary>
              <div className="check-row">
                <label><input type="radio" name="drill" checked={drill==="none"} onChange={()=>setDrill("none")} />Normal recovery</label>
                <label><input type="radio" name="drill" checked={simulateBadPatch} onChange={()=>setDrill("bad-patch")} />Simulate bad patch (contract should block it)</label>
                <label><input type="radio" name="drill" checked={simulateRollback} onChange={()=>setDrill("rollback")} />Simulate post-deploy fault (expect rollback)</label>
                {provider!=="offline" && provider!=="auto" && native(provider) &&
                  <label><input type="radio" name="drill" checked={drill==="strict"} onChange={()=>setDrill("strict")} />Strict provider test (stop if the model fails)</label>}
              </div>
            </details>
            <div className="actions" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="btn" disabled={!canRun} onClick={() => { setLauncherOpen(false); setTab("benchmark"); }}>
                Configure benchmark
              </button>
              <button type="button" className={drill==="none" ? "btn btn-primary" : "btn btn-break"} disabled={!canRun} onClick={() => void breakAndRun()}>
                {drill==="none" ? "Run Controlled Incident" : "Run failure drill"}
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
