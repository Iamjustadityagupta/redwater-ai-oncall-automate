"use client";
import {useEffect,useState} from 'react';
import V0 from "../incident-war-room/panel";
import V1 from "../live-observability/panel";
import V2 from "../causal-graph-explorer/panel";
import V3 from "../ai-investigation-console/panel";
import V4 from "../remediation-workbench/panel";
import V5 from "../approvals/panel";
import V6 from "../recovery-proof/panel";
import V7 from "../incident-memory/panel";
import V8 from "../admin-settings/panel";
type Incident={id:string,status:string,timeline?:unknown,baseline?:unknown,recovery?:unknown,failure_metrics?:unknown,investigation?:{graph?:unknown},repair?:unknown,policy_decision?:unknown,recovery_proof?:unknown};
type State={busy:boolean,incident:Incident|null,error:string|null};
const tabs=["incident-war-room", "live-observability", "causal-graph-explorer", "ai-investigation-console", "remediation-workbench", "approvals", "recovery-proof", "incident-memory", "admin-settings"];
export default function Home(){
 const [token,setToken]=useState('');const [scenario,setScenario]=useState('repair');const [tab,setTab]=useState(tabs[0]);const [state,setState]=useState<State>({busy:false,incident:null,error:null});const [error,setError]=useState('');const [history,setHistory]=useState<unknown>(null);const [proof,setProof]=useState<unknown>(null);
 const [provider,setProvider]=useState("offline");const [consent,setConsent]=useState(false);
 const incident=state.incident;const metrics={baseline:incident?.baseline,failure:incident?.failure_metrics,recovery:incident?.recovery};const settings={scope:'Local demo only',externalAI:provider,consent,productionDeployments:false};
 async function request(path:string,options:RequestInit={}){const response=await fetch('/control/'+path,{...options,headers:{'Authorization':'Bearer '+token,'Content-Type':'application/json',...options.headers},cache:'no-store'});if(!response.ok)throw Error('API returned '+response.status);return response.json()}
 useEffect(()=>{if(!token)return;let stopped=false;async function tick(){try{const s=await request('state');if(!stopped){setState(s);setError('')}}catch(e){if(!stopped)setError(String(e))}}void tick();const interval=setInterval(tick,1000);return()=>{stopped=true;clearInterval(interval)}},[token]);
 async function run(){try{setProof(null);await request('runs',{method:'POST',body:JSON.stringify({scenario,provider,consent_external:consent})});setState(await request('state'))}catch(e){setError(String(e))}}
 async function loadHistory(){try{setHistory(await request('history'))}catch(e){setError(String(e))}}
 async function checkProof(){if(!incident)return;try{setProof(await request('proofs/'+encodeURIComponent(incident.id)))}catch(e){setError(String(e))}}
 function panel(){switch(tab){case "incident-war-room": return <V0 data={incident?.timeline}/>;
case "live-observability": return <V1 data={metrics}/>;
case "causal-graph-explorer": return <V2 data={incident?.investigation?.graph}/>;
case "ai-investigation-console": return <V3 data={incident?.investigation}/>;
case "remediation-workbench": return <V4 data={incident?.repair}/>;
case "approvals": return <V5 data={incident?.policy_decision}/>;
case "recovery-proof": return <V6 data={incident?.recovery_proof}/>;
case "incident-memory": return <V7 data={history}/>;
case "admin-settings": return <V8 data={settings}/>;
default:return null}}
 return <main><header><div><small>RELIABILITY CONTROL PLANE / LOCAL</small><h1>AEGIS Ω — OMEGA</h1></div><strong>{state.busy?'RUNNING':incident?.status||'STANDBY'}</strong></header><p>Evidence-first investigation. Policy-bound remediation. Independent recovery gates.</p><section><label>Local API bearer token <input type="password" value={token} onChange={e=>setToken(e.target.value)} autoComplete="off" /></label><label>Scenario <select value={scenario} onChange={e=>setScenario(e.target.value)}>{['repair','bad-patch','rollback','low-traffic','latency'].map(s=><option key={s}>{s}</option>)}</select></label><label>AI mode <select value={provider} onChange={e=>{setProvider(e.target.value);setConsent(false)}}>{["offline","auto","local","gemini","gemini-alt","ollama","docker-model"].map(p=><option key={p}>{p}</option>)}</select></label>{provider!=="offline"&&<label><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/> Allow Gemini cloud to receive synthetic demo evidence (optional for auto)</label>}<button disabled={!token||state.busy||(["gemini","gemini-alt"].includes(provider)&&!consent)} onClick={run}>Run incident</button> <button disabled={!token} onClick={loadHistory}>Load history</button> <button disabled={!token||!incident||state.busy} onClick={checkProof}>Verify proof bundle</button>{(error||state.error)&&<p className="warning">{error||state.error}</p>}</section><nav>{tabs.map(t=><button key={t} className={tab===t?'active':''} onClick={()=>setTab(t)}>{t.replaceAll('-',' ')}</button>)}</nav>{panel()}{proof!=null&&<section><h2>Independent integrity check</h2><pre>{JSON.stringify(proof,null,2)}</pre></section>}<p>Local synthetic traffic only. A passing gate is not a production SLO guarantee.</p></main>
}
