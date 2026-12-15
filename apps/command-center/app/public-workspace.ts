import { useEffect, useRef, useState } from "react";
import records from "./recordings.json";
import type { ApiState, Incident } from "./types";

export const hosted = process.env.NEXT_PUBLIC_AEGIS_MODE === "hosted";
export const remote = hosted || process.env.NEXT_PUBLIC_AEGIS_MODE === "demo";
export const saved = records as Incident[];
export const presets = saved.filter(row => row.status === "RESOLVED");
const initial = presets.find(row => row.service === "pricing") ?? presets[0];

async function publicRequest<T>(path: string, body?: object, timeout=15000): Promise<T> {
  const res = await fetch("/control/public/" + path, {
    method: body ? "POST" : "GET", cache: "no-store", credentials: "omit",
    signal: AbortSignal.timeout(timeout),
    ...(body && {headers: {"Content-Type":"application/json"}, body: JSON.stringify(body)})
  });
  if (!res.ok) {
    const detail = (await res.json().catch(()=>null))?.detail;
    throw Error(typeof detail === "string" ? detail : "Worker unavailable. Retry in a moment.");
  }
  return res.json();
}

export function usePublicWorkspace(active:boolean) {
  const [ready,setReady] = useState(false);
  const [job,setJob] = useState("");
  const [state,setState] = useState<ApiState>({busy:false,incident:initial,error:null});
  const [runs,setRuns] = useState<Incident[]>([]);
  const keys = useRef(new Map<string,string>());
  const starting = useRef(false);
  useEffect(()=>{
    if (!active || !hosted) return;
    let stopped=false;
    let timer:ReturnType<typeof setTimeout>;
    async function connect(){
      let ok=false;
      try { ok=(await publicRequest<{synthetic_runs:boolean}>("capabilities",undefined,60000)).synthetic_runs === true; }
      catch { /* The saved measurements remain usable during cold starts. */ }
      if (!stopped) {
        setReady(ok);
        if (!ok) timer=setTimeout(connect,30000);
      }
    }
    void connect();
    return ()=>{stopped=true;clearTimeout(timer)};
  },[active]);

  useEffect(()=>{
    if (!job) return;
    let stopped=false;
    let timer:ReturnType<typeof setTimeout>;
    let retries=0;
    const started=Date.now();
    async function poll(){
      try {
        const response=await publicRequest<ApiState>("runs/"+job);
        if (stopped) return;
        retries=0;
        if (response.error) {
          setState({busy:false,incident:initial,error:response.error});
          setJob(""); return;
        }
        setState(response);
        if (!response.busy) {
          const r=response.incident;
          if (r) {
            keys.current.set(r.id,job);
            setRuns(prev=>[r,...prev].slice(0,12));
          }
          setJob("");return;
        }
      } catch {
        if (stopped) return;
        retries++;
      }
      if (retries>=3 || Date.now()-started>180000) {
        setJob("");
        setState({busy:false,incident:initial,error:"Lost contact with the worker. Showing saved pricing evidence."});
        return;
      }
      timer=setTimeout(poll,1200);
    }
    void poll();
    return ()=>{stopped=true;clearTimeout(timer)};
  },[job]);

  async function start(scenario_id:string,drill:string){
    if (starting.current || state.busy) return;
    starting.current=true;
    setState({busy:true,incident:null,error:null});
    try {
      const result=await publicRequest<{job:string}>("runs",{scenario_id,drill},70000);
      if (!result.job) throw Error("No run was started.");
      setReady(true);
      setJob(result.job);
    } catch(err) {
      setState({busy:false,incident:state.incident || initial,error:err instanceof Error?err.message:"Could not start the incident."});
    } finally {starting.current=false}
  }

  async function verify(id:string) {
    const key=keys.current.get(id);
    if (key) return publicRequest<{integrity:Incident["proof_integrity"],recomputed:Incident["proof_recomputed"]}>("runs/"+key+"/proof");
    const result=await publicRequest<{recordings:Incident[]}>("replay",undefined,65000);
    const row=result.recordings.find(record=>record.id===id);
    const local=saved.find(record=>record.id===id);
    if (!row || !local || JSON.stringify(row)!==JSON.stringify(local))
      throw Error("Saved evidence differs from the API. Refresh the dashboard.");
    return {integrity:row.proof_integrity,recomputed:row.proof_recomputed};
  }

  function dismissError() { setState(previous=>({...previous,error:null})); }
  return {ready,state,start,verify,dismissError,history:[...runs,...saved],isSaved:(id:string)=>saved.some(r=>r.id===id)};
}
