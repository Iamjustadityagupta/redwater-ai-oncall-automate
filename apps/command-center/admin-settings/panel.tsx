"use client";

import { StatusBadge } from "../components/shared";

export default function View({
  providers,
  provider,
  consent,
  repo,
  onRepoChange,
  approvePr,
  onApprovePrChange,
  notifyN8n,
  onNotifyN8nChange,
  allowExternal,
  onAllowExternalChange,
  onRefreshProviders,
  canRefresh,
}: {
  providers: Record<string, boolean> | null;
  provider: string;
  consent: boolean;
  repo: string;
  onRepoChange: (v: string) => void;
  approvePr: boolean;
  onApprovePrChange: (v: boolean) => void;
  notifyN8n: boolean;
  onNotifyN8nChange: (v: boolean) => void;
  allowExternal: boolean;
  onAllowExternalChange: (v: boolean) => void;
  onRefreshProviders: () => void;
  canRefresh: boolean;
}) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="card">
        <div className="card-head">
          <h2>AI Provider Readiness &amp; Safety Boundaries</h2>
          <button className="btn" disabled={!canRefresh} onClick={onRefreshProviders}>
            Check Providers
          </button>
        </div>
        <div className="bento-3">
          {providers ? (
            Object.entries(providers).map(([name, ready]) => (
              <div className="kpi-card" key={name}>
                <span className="kpi-label">{name}</span>
                <div style={{ marginTop: 6 }}>
                  <StatusBadge status={ready ? "HEALTHY" : "STANDBY"} />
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
              <input type="checkbox" checked={allowExternal} onChange={(e) => onAllowExternalChange(e.target.checked)} />
              Allow outbound Olostep / GitHub / n8n calls
            </label>
            <label>
              <input type="checkbox" checked={approvePr} onChange={(e) => onApprovePrChange(e.target.checked)} />
              Publish Draft PR on verified fix
            </label>
            <label>
              <input type="checkbox" checked={notifyN8n} onChange={(e) => onNotifyN8nChange(e.target.checked)} />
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
