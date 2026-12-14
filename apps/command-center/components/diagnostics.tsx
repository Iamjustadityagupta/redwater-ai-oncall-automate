"use client";

import { useState } from "react";

type RequestApi = <T>(path: string, options?: RequestInit) => Promise<T>;
type Frame = {report:string;line:number;frame?:string;source_line?:number;match?:string};
export type Report = {
  reports: {id:string;name:string;platform:string;hits:number;lines:number;limited:boolean}[];
  signals: {signal:string;platform:string;hits:number;next_check:string;examples:Frame[]}[];
  hits:number;limited:boolean;
};
export type Quality = {error?:string;checked:number;skipped:number;total:number;findings:{rule:string;path:string;line:number;message:string}[]};

const samples = [
  {name:"billing.wer",text:"EventType=APPCRASH\nException Code: 0xc0000005"},
  {name:"checkout.logcat",text:"AndroidRuntime: java.lang.NullPointerException\n at app.Checkout.load(Checkout.kt:42)\nAndroidRuntime: java.lang.NullPointerException\n at app.Checkout.load(Checkout.kt:42)"},
  {name:"editor.crash",text:"OS Version: Mac OS X\nException Type: EXC_BAD_ACCESS"},
  {name:"reader.ips",text:'{"os_version":"iPhone OS 18.0"}\n{"termination":{"code":"0x8badf00d"}}'},
];

function save(report:Report) {
  const link = document.createElement("a");
  link.href=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:"application/json"}));
  link.download="app-diagnostics.json";
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}

export function Signals({report}:{report:Report}) {
  return <section className="card">
    <div className="card-head"><h2>Crash signals</h2><button className="btn" onClick={()=>save(report)}>Export JSON</button></div>
    <div className="diag-metrics">
      {[[report.reports.length,"Reports"],[report.hits,"Matching lines"],[report.signals.length,"Signal groups"]].map(([value,title])=>
        <div key={title}><strong>{value}</strong>{title}</div>)}
    </div>
    <p className="muted">Matches are observations. Several lines may describe one crash. Nearby source frames are leads to check against the same build.</p>
    {report.limited&&<p className="notice-err">Partial coverage. Only the first 50,000 lines and 16,384 characters per line were checked.</p>}
    {report.reports.map(r=><div className="diag-file" key={r.id}><code>{r.id}</code> {r.name} · {r.platform} · {r.lines} lines · {r.hits} matches {r.limited?"· partial":""}</div>)}
    {!report.hits&&<p>No supported pattern found. Try a symbolicated crash report or include the exception and surrounding frames.</p>}
    {report.signals.map(s=><article className="diag-signal" key={s.platform+s.signal}>
      <small>{s.platform} · {s.hits} matching {s.hits===1?"line":"lines"}</small>
      <h3>{s.signal}</h3><p>{s.next_check}</p>
      {s.examples.map(e=><code key={e.report+":"+e.line}>{e.report} · line {e.line}{e.frame && <> → {e.match||e.frame}:{e.source_line} {e.match?"· source located":"· frame only"}</>}</code>)}
    </article>)}
  </section>;
}

export function QualityReview({quality,web=false}:{quality:Quality;web?:boolean}) {
  return <section className="card"><h2>{web?"JavaScript & TypeScript syntax":"Python code review"}</h2>
    {quality.error&&<p className="notice-err">{quality.error}</p>}
    <p className="muted">{web?"TypeScript parser":"Pyflakes"} · {quality.checked} checked · {quality.skipped} could not be parsed or checked · {quality.total} selected findings</p>
    {quality.total>quality.findings.length&&<p>Showing the first {quality.findings.length} findings.</p>}
    {quality.findings.map((f,i)=><article className="diag-signal" key={i}><small>{f.rule}</small><code>{f.path}:{f.line}</code><p>{f.message}</p></article>)}
  </section>;
}

export default function Diagnostics({request,connected}:{request:RequestApi;connected:boolean}) {
  const [files,setFiles]=useState<File[]>([]);
  const [text,setText]=useState("");
  const [sample,setSample]=useState(false);
  const [platform,setPlatform]=useState("Auto");
  const [report,setReport]=useState<Report|null>(null);
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [advice,setAdvice]=useState<Record<string,unknown>|null>(null);
  const reset=()=>{setReport(null);setAdvice(null);setError("");};
  async function scan() {
    reset();setBusy("scan");
    try {
      const input = sample ? [...samples] : [];
      if (!sample) {
        if(files.length+Number(!!text.trim())>20||files.some(f=>f.size>2097152)||files.reduce((n,f)=>n+f.size, new Blob([text]).size)>4194304)
          throw Error("Choose up to 20 reports. Limit 2 MiB each and 4 MiB combined.");
        for(const file of files) {
          const bytes=new Uint8Array(await file.arrayBuffer());
          const encoding=bytes[0]===255&&bytes[1]===254?"utf-16le":bytes[0]===254&&bytes[1]===255?"utf-16be":"utf-8";
          input.push({name:file.name,text:new TextDecoder(encoding,{fatal:true}).decode(bytes)});
        }
        if(text.trim()) input.push({name:"pasted.log",text});
      }
      setReport(await request<Report>("diagnostics",{method:"POST",body:JSON.stringify({files:input,platform})}));
    } catch(e){setError(String(e));} finally {setBusy("");}
  }
  async function explain() {
    if(!report)return;
    setBusy("ai");setError("");setAdvice(null);
    try {
      const records=report.signals.slice(0,12).map((s,i)=>({
        id:"E"+(i+1),path:"signal-"+(i+1)+".log",
        text:s.platform+" app: "+s.signal+"; "+s.hits+" matching lines. First observed in "+s.examples[0].report+" line "+s.examples[0].line
      }));
      setAdvice(await request<Record<string,unknown>>("ai/analyze",{method:"POST",body:JSON.stringify({provider:"ollama",consent_external:false,evidence:{records}})}));
    }catch(e){setError(String(e));}finally{setBusy("");}
  }
  return <div className="operator-stack">
    <section className="card">
      <div className="card-head"><h2>Analyze app crash reports</h2>
        <button className="btn" disabled={!!busy} onClick={()=>{reset();setSample(!sample);setPlatform("Auto");}}>{sample?"Use my reports":"Try four samples"}</button>
      </div>
      <p className="muted">Windows WER · macOS and iOS crash reports · Android Logcat. Only the text you select is analyzed locally. No device connection required.</p>
      {!connected&&<div className="notice-err">Connect the local API to analyze reports.</div>}
      {sample?<div className="diag-file">Sample mode · Four synthetic reports. Your files and pasted text are excluded.</div>:<>
      <div className="field"><label htmlFor="reports">Text reports · 20 files maximum · 2 MiB each · 4 MiB total</label>
        <input id="reports" type="file" multiple disabled={!!busy} accept=".wer,.ips,.crash,.txt,.log,.json,.jsonl,.logcat" onChange={e=>{reset();setFiles(Array.from(e.target.files||[]));}}/>
        {!!files.length&&<span>{files.map(f=>f.name).join(", ")}</span>}</div>
      <div className="field"><label htmlFor="diagnostic-text">Or paste an exception and nearby stack frames</label>
        <textarea id="diagnostic-text" rows={5} value={text} disabled={!!busy} onChange={e=>{reset();setText(e.target.value);}}/></div></>}
      <div className="actions">
        <select aria-label="Platform" value={platform} disabled={!!busy||sample} onChange={e=>{reset();setPlatform(e.target.value);}}>
          {["Auto","Windows","macOS","Android","iOS"].map(p=><option key={p} value={p}>{p==="Auto"?"Detect platform":p}</option>)}
        </select>
        <button className="btn btn-primary" disabled={!connected||!!busy||(!sample&&!text.trim()&&!files.length)} onClick={scan}>{busy==="scan"?"Analyzing…":"Analyze reports"}</button>
      </div>
      <p className="muted">For source matching, upload a ZIP containing logs and the matching source code in Repository Scan.</p>
    </section>
    {error&&<div role="alert" className="notice-err">{error}</div>}
    {report&&<Signals report={report}/>}
    {!!report?.hits&&<section className="card"><div className="card-head"><h2>Local second opinion</h2>
      <button className="btn btn-primary" disabled={!connected||!!busy} onClick={explain}>{busy==="ai"?"Asking Ollama…":"Ask Ollama"}</button></div>
      <p className="muted">Only the first 12 grouped signal summaries go to local Ollama. Raw text and filenames stay out of this request. Verify any hypothesis against the original report.</p>
      {advice&&<pre className="operator-json">{JSON.stringify(advice,null,2)}</pre>}
    </section>}
  </div>;
}
