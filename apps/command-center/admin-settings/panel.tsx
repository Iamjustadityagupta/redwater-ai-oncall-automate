"use client";

import { useState } from "react";
import { StatusBadge } from "../components/shared";

export default function View({
  request,
  providers,
  provider,
  consent,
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
}: {
  request: <T>(path:string)=>Promise<T>;
  providers: Record<string, boolean> | null;
  provider: string;
  consent: boolean;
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
  async function check() {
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
        <p className="muted">Configuration status only. Check Providers queries local model lists without generating a response.</p>
        {error&&<p role="alert">{error}</p>}
        {models&&Object.entries(models).map(([name,item])=><p key={name}><strong>{name}</strong> · {item.model} · {item.state.replace(/_/g," ")}</p>)}
        <div className="bento-3">
          {providers ? (
            Object.entries(providers).map(([name, ready]) => (
              <div className="kpi-card" key={name}>
                <span className="kpi-label">{name}</span>
                <div style={{ marginTop: 6 }}>
                  <StatusBadge status={ready ? "CONFIGURED" : "STANDBY"} />
                </div>
              </div>
            ))
          ) : (
            <p className="muted">Enter local bearer token and click Check Providers.</p>
          )}
        </div>
      </div>

      <div className="card">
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
          Active AI mode: <span className="mono">{provider}</span> · Cloud AI consent: <span className="mono">{String(consent)}</span> · No automatic merge or production mutation.
        </p>
      </div>
    </div>
  );
}
