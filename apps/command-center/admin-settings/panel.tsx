"use client";

import { useState } from "react";
import { StatusBadge } from "../components/shared";
import type { VerificationOptions } from "../app/types";

export default function View({
  request,
  options,
  providers,
  provider,
  repo,
  onRepoChange,
  replayCandidate,
  onReplayCandidateChange,
  notifyN8n,
  onNotifyN8nChange,
  allowExternal,
  onAllowExternalChange,
  onRefreshProviders,
  canRefresh,
  onOwnerAccess,
}: {
  onOwnerAccess?: () => void;
  request: <T>(path:string, options?: RequestInit)=>Promise<T>;
  options: VerificationOptions | null;
  providers: Record<string, boolean> | null;
  provider: string;
  repo: string;
  onRepoChange: (v: string) => void;
  replayCandidate: boolean;
  onReplayCandidateChange: (v: boolean) => void;
  notifyN8n: boolean;
  onNotifyN8nChange: (v: boolean) => void;
  allowExternal: boolean;
  onAllowExternalChange: (v: boolean) => void;
  onRefreshProviders: () => void;
  canRefresh: boolean;
}) {
  const [models,setModels]=useState<Record<string,{model?:string;state:string}>|null>(null);
  const [checking,setChecking]=useState(false);
  const [error,setError]=useState("");
  const [probe,setProbe]=useState<{ok:boolean;message:string}|null>(null);
  async function testOllama() {
    setChecking(true); setProbe(null); setError("");
    try { setProbe(await request<{ok:boolean;message:string}>("ai/test-ollama",{method:"POST"})); }
    catch(e) { setError(String(e)); } finally { setChecking(false); }
  }
  async function check() {
    setProbe(null);
    setError(""); setChecking(true); setModels(null); onRefreshProviders();
    try { setModels(await request<Record<string,{model?:string;state:string}>>("ai/local-inventory")); }
    catch(e) { setError(String(e)); } finally { setChecking(false); }
  }
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="card">
        <div className="card-head">
          <h2>AI Provider Readiness &amp; Safety Boundaries</h2>
          <button className="btn" disabled={!canRefresh||checking} onClick={check}>
            {checking?"Checking…":"Check Providers"}
          </button>
        </div>
        <p className="muted">Check Providers reads the model inventory of this API worker. Locally installed laptop models are available through the local launcher.</p>
        {providers?.ollama && <><button className="btn btn-primary" disabled={!canRefresh||checking} onClick={testOllama}>Test Ollama</button>
        <small> Sends only a fixed JSON test prompt.</small></>}
        {probe && <div role="status" className={probe.ok?"muted":"notice-err"}>{probe.ok?"Generation passed":"Generation unavailable"} · {probe.message}</div>}
        {error&&<p role="alert">{error}</p>}
        {models && Object.entries(models).filter(([name])=>providers?.[name]).map(([name,item])=><p key={name}><strong>{name}</strong> · {item.model} · {item.state.replace(/_/g," ")}</p>)}
        <div className="bento-3">
          {providers ? (
            Object.entries(providers).map(([name, ready]) => (
              <div className="kpi-card" key={name}>
                <span className="kpi-label">{name==="docker-model" ? "Docker Model Runner" : name}</span>
                <div style={{ marginTop: 6 }}>
                  <StatusBadge status={ready ? models?.[name]?.state || "CONFIGURED" : options?.checks[name] ? "SAVED REVIEW" : "DISABLED"} />
                </div>
              </div>
            ))
          ) : (
            <p className="muted">Waiting for provider details…</p>
          )}
        </div>
      </div>

      <section className="card">
        <h2>Verification and model reviews</h2>
        <p className="muted">{options?.docker.ready ? "Live Docker verification is ready." : "The local fixture runs on this worker. Require Docker needs a live engine and the Python image."}</p>
        {options?.hosted && !providers?.ollama && !providers?.["docker-model"] && <p className="muted">Auto and Local match current evidence to six known failures using TF-IDF. Saved reviews only apply to the exact source, repair and test contract used in CI.</p>}
        {options && Object.entries(options.checks).map(([engine,item])=><p key={engine}>
          <strong>{engine==="docker" ? "Docker contract checks" : engine==="ollama" ? "Ollama" : "Docker Model Runner"}</strong>
          {item.model && " · " + item.model} · {item.scenarios.length}/6 scenarios ·{" "}
          <a target="_blank" rel="noreferrer" href={"https://github.com/Iamjustadityagupta/redwater-ai-oncall-automate/actions/runs/"+item.run}>View CI run</a>
        </p>)}
      </section>

      {onOwnerAccess ? <section className="card">
        <h2>Operator session</h2>
        <p className="muted">Your runs and proofs are isolated in this tab. Download the evidence before refreshing. Monitoring stops after three minutes.</p>
        <p className="muted">Only the project owner can access private runs, publish pull requests or send webhooks.</p>
        <button className="btn" onClick={onOwnerAccess}>Owner sign-in</button>
      </section> : <div className="card">
        <div className="card-head">
          <h2>External Integrations (Explicit Opt-In Only)</h2>
          <StatusBadge status={allowExternal ? "ACTIVE" : "LOCAL_ONLY"} />
        </div>
        <div className="bento-2">
          <div className="field">
            <label htmlFor="gh-repo">Target GitHub Repo (owner/repo, optional for Draft PR)</label>
            <input
              id="gh-repo"
              type="text"
              placeholder="owner/redwater-ai-oncall-automate"
              value={repo}
              onChange={(e) => onRepoChange(e.target.value)}
            />
          </div>
          <div className="check-row" style={{ alignItems: "flex-end" }}>
            <label>
              <input type="checkbox" checked={allowExternal} onChange={(e) => { onAllowExternalChange(e.target.checked); if (!e.target.checked) onNotifyN8nChange(false); }} />
              Allow outbound Olostep / GitHub / n8n calls
            </label>
            <label>
              <input type="checkbox" checked={replayCandidate} onChange={(e) => onReplayCandidateChange(e.target.checked)} />
              Run Keploy locally on the candidate (port 8080). Review and approve the PR separately.
            </label>
            <label>
              <input type="checkbox" disabled={!allowExternal} checked={notifyN8n} onChange={(e) => onNotifyN8nChange(e.target.checked)} />
              Send terminal summary to n8n webhook
            </label>
          </div>
        </div>
        <p className="muted" style={{ margin: 0, fontSize: 12 }}>
          Active AI mode <span className="mono">{provider}</span> · No automatic merge or production mutation.
        </p>
      </div>}
    </div>
  );
}
