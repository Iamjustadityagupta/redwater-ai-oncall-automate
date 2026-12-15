"use client";

import { useState } from "react";
import { StatusBadge } from "../components/shared";

export default function View({
  request,
  cloud,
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
  onOwnerAccess,
}: {
  onOwnerAccess?: () => void;
  request: <T>(path:string, options?: RequestInit)=>Promise<T>;
  cloud: Record<string,{configured:boolean;model?:string;reason?:string}>;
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
  const [probe,setProbe]=useState<{ok:boolean;message:string}|null>(null);
  const [cloudTestConsent,setCloudTestConsent] = useState(false);
  const [cloudResults,setCloudResults] = useState<Record<string,{ok:boolean;message:string}>>({});
  async function testCloud(name:string) {
    if (!cloudTestConsent || !cloud[name]?.configured) return;
    setChecking(true); setError("");
    setCloudResults(prev=>Object.fromEntries(Object.entries(prev).filter(([key])=>key!==name)));
    try {
      const result=await request<{ok:boolean;message:string}>("ai/test-gemini",{
        method:"POST",body:JSON.stringify({provider:name,consent_external:true})
      });
      setCloudResults(prev=>({...prev,[name]:result}));
    } catch(e) { setError(String(e)); } finally { setChecking(false); }
  }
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
        <p className="muted">Check Providers reads the API server’s model lists without generating a response. Hosted sessions cannot reach models on your laptop.</p>
        <button className="btn btn-primary" disabled={!canRefresh||checking||!providers?.ollama} onClick={testOllama}>Test Ollama</button>
        <small> Sends a fixed JSON prompt to the local model. No incident data is included.</small>
        {probe && <div role="status" className={probe.ok?"muted":"notice-err"}>{probe.ok?"Generation passed":"Generation unavailable"} · {probe.message}</div>}
        {error&&<p role="alert">{error}</p>}
        {models&&Object.entries(models).map(([name,item])=><p key={name}><strong>{name}</strong> · {item.model} · {item.state.replace(/_/g," ")}</p>)}
        <div className="bento-3">
          {providers ? (
            Object.entries(providers).filter(([name])=>!name.startsWith("gemini")).map(([name, ready]) => (
              <div className="kpi-card" key={name}>
                <span className="kpi-label">{name}</span>
                <div style={{ marginTop: 6 }}>
                  <StatusBadge status={models?.[name]?.state || (ready ? "CONFIGURED" : "DISABLED")} />
                </div>
              </div>
            ))
          ) : (
            <p className="muted">Waiting for provider details…</p>
          )}
        </div>
      </div>

      <section className="card">
        <h2>Gemini · optional cloud models</h2>
        <p className="muted">For a non-billed project, launch from the project folder with <code>python start.py --gemini</code>. Enter the key in the terminal only. Both routes use the same Google AI Studio key.</p>
        {Object.values(cloud).some(m=>m.configured) && <label className="operator-check">
          <input type="checkbox" checked={cloudTestConsent} onChange={e=>setCloudTestConsent(e.target.checked)}/>
          Allow a fixed JSON test prompt to Google. No incident data is sent. Tests use quota.
        </label>}
        <div className="bento-2">
          {["gemini","gemini-alt"].map(name=><div key={name} className="kpi-card">
            <strong>{name} · {cloud[name]?.model || "Setup required"}</strong>
            {cloud[name]?.configured ? <>
              <button className="btn" disabled={!canRefresh||checking||!cloudTestConsent} onClick={()=>testCloud(name)}>Test {name}</button>
              {cloudResults[name] && <p role="status">{cloudResults[name].ok?"Generation passed":"Check failed"} · {cloudResults[name].message}</p>}
            </> : <p>{cloud[name]?.reason || "Check provider configuration."}</p>}
          </div>)}
        </div>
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
          Active AI mode: <span className="mono">{provider}</span> · Cloud AI consent: <span className="mono">{String(consent)}</span> · No automatic merge or production mutation.
        </p>
      </div>}
    </div>
  );
}
