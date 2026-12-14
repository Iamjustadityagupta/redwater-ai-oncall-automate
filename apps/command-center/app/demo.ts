"use client";

import { useCallback, useEffect, useState } from "react";
import recordings from "./recordings.json";
import type { Incident } from "./types";

export const mode = process.env.NEXT_PUBLIC_AEGIS_MODE || "local";
export const samples: Incident[] = recordings;
export const demoTabs = new Set(["incident-war-room", "live-observability", "ai-investigation-console",
  "remediation-workbench", "recovery-proof", "rehearsal"]);
export const replayRequest = async <T,>(_path:string):Promise<T> => samples.map(r=>({
  id:r.id, title:r.scenario_title, status:r.status, elapsed:r.elapsed_seconds,
  candidate:r.canary?.candidate, reference:r.canary?.reference, rollback:r.rollback,
  budget:r.latency_budget_ms, gates:r.recovery_proof?.gates, diff:r.repair?.diff,
  cause:r.diagnosis?.suspected_cause
})) as T;

export function useDemo(active:boolean) {
  const [index,select] = useState(samples.findIndex(r=>r.service==="checkout" && r.status==="RESOLVED"));
  const [status,setStatus] = useState("Bundled recording");
  const [attempt,retry] = useState(0);
  const refresh = useCallback(()=>retry(n=>n+1),[]);
  useEffect(()=>{
    if (!active || mode==="demo") return;
    let stopped=false;
    const controller = new AbortController();
    const timeout = setTimeout(()=>controller.abort(), 65000);
    setStatus("Checking saved evidence…");
    fetch("/control/public/replay",{cache:"no-store",signal:controller.signal,credentials:"omit"})
      .then(async response=>{
        if (stopped) return;
        if (response.status===409) {setStatus("Server verification failed · Showing bundled copy");return;}
        if (!response.ok) throw Error();
        const data=await response.json();
        if (stopped) return;
        const matches = data.schema===1 && JSON.stringify(data.recordings)===JSON.stringify(samples);
        setStatus(matches ? "Rechecked by API" : "Archive mismatch · Showing bundled copy");
      })
      .catch(()=>{if (!stopped) setStatus("API unavailable · Bundled recording");})
      .finally(()=>clearTimeout(timeout));
    return ()=>{stopped=true; clearTimeout(timeout); controller.abort();};
  },[active,attempt]);
  return {index,select,run:samples[index] || samples[0],status,refresh};
}
