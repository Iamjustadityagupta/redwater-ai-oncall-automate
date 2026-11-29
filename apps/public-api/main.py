"""Single-operator local API. Explicit bearer token; never bind publicly."""
import os, secrets, threading, json, asyncio
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, HTTPException, Depends, Header, WebSocket, WebSocketDisconnect
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from oncall.workflow import execute
from oncall.proof import verify_proof
from oncall.runner import ROOT
from packages.domain_loader import domain

from packages.local_config import load_local_env
load_local_env()
gateway=domain("domains.04-agentic-intelligence.model-gateway.omega_ai")

TOKEN=os.environ.get("AEGIS_API_TOKEN") or secrets.token_urlsafe(32)
RUNS=Path(os.environ.get("AEGIS_RUNS_DIR",str(ROOT/"runs"))).resolve()
LOCK=threading.Lock()
STATE={"busy":False,"incident":None,"error":None}
app=FastAPI(title="Aegis Omega local control API",version="0.1.0")
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1","testserver","api"])

class Analysis(BaseModel):
    model_config=ConfigDict(extra="forbid")
    provider: Literal["auto","local","gemini","gemini-alt","ollama","docker-model"]
    evidence: dict
    consent_external: bool=False

class Run(BaseModel):
    model_config=ConfigDict(extra="forbid")
    scenario: Literal["repair","bad-patch","rollback","low-traffic","latency"]="repair"
    gemini: bool=False
    provider: Literal["offline","auto","local","gemini","gemini-alt","ollama","docker-model"] | None=None
    consent_external: bool=False

def auth(authorization: str=Header(default="")):
    if not secrets.compare_digest(authorization.encode(),("Bearer "+TOKEN).encode()): raise HTTPException(401,"Unauthorized")

def snapshot():
    with LOCK: return json.loads(json.dumps(STATE))

def update(incident):
    with LOCK: STATE["incident"]=incident

def worker(body):
    try:
        result,_=execute(RUNS,ai=body.gemini,bad_patch=body.scenario=="bad-patch",postdeploy_fault=body.scenario=="rollback",insufficient_traffic=body.scenario=="low-traffic",latency_fault=body.scenario=="latency",on_event=update,ai_mode=body.provider or ("gemini" if body.gemini else "offline"),consent_external=body.consent_external)
        update(result)
    except Exception as exc:
        with LOCK: STATE["error"]=type(exc).__name__
    finally:
        with LOCK: STATE["busy"]=False

@app.get("/health")
def health(): return {"status":"ok","scope":"local-demo"}

@app.get("/v1/ai/providers",dependencies=[Depends(auth)])
def providers(): return gateway.readiness()

@app.post("/v1/ai/analyze",dependencies=[Depends(auth)])
def analyze(body:Analysis):
    if body.provider in gateway.CLOUD and not body.consent_external: raise HTTPException(400,"External evidence transmission requires explicit consent")
    try: return gateway.analyze(body.evidence,body.provider,consent=body.consent_external)
    except ValueError as exc: raise HTTPException(400,str(exc)) from None
    except gateway.AIError as exc: raise HTTPException(502,str(exc)) from None

@app.get("/v1/state",dependencies=[Depends(auth)])
def state(): return snapshot()

@app.post("/v1/runs",status_code=202,dependencies=[Depends(auth)])
def run(body:Run):
    if (body.gemini or body.provider in gateway.CLOUD) and not body.consent_external: raise HTTPException(400,"External evidence transmission requires explicit consent")
    if body.provider not in (None,"offline") and not gateway.readiness()[body.provider]: raise HTTPException(400,"Selected AI provider is not configured")
    with LOCK:
        if STATE["busy"]: raise HTTPException(409,"Run already active")
        STATE.update(busy=True,incident=None,error=None)
    try: threading.Thread(target=worker,args=(body,),daemon=True).start()
    except Exception:
        with LOCK: STATE["busy"]=False
        raise
    return {"accepted":True,"scope":"local synthetic fixture"}

@app.get("/v1/history",dependencies=[Depends(auth)])
def history():
    rows=[]
    for p in sorted(RUNS.glob("*/incident.json"),key=lambda p:p.stat().st_mtime,reverse=True)[:30]:
        if p.is_symlink() or not p.resolve().is_relative_to(RUNS): continue
        try: rows.append(json.loads(p.read_text()))
        except (OSError,ValueError): continue
    return rows

@app.get("/v1/proofs/{incident_id}",dependencies=[Depends(auth)])
def proof(incident_id:str):
    import re
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}",incident_id): raise HTTPException(400,"Invalid incident ID")
    folder=(RUNS/incident_id).resolve()
    if not folder.is_relative_to(RUNS) or not folder.is_dir(): raise HTTPException(404,"Incident not found")
    return {"integrity":verify_proof(folder),"recomputed":domain("domains.09-verification.evidence-integrity.recompute").recalculate(folder)}

@app.websocket("/v1/stream")
async def stream(ws:WebSocket):
    # Clients must authenticate in the first message; never use URL query secrets.
    origin=ws.headers.get("origin")
    if origin and origin not in {"http://127.0.0.1:3000","http://localhost:3000"}: await ws.close(code=1008); return
    await ws.accept()
    try:
        provided=await asyncio.wait_for(ws.receive_text(),5)
        if not secrets.compare_digest(provided.encode(),TOKEN.encode()): await ws.close(code=1008); return
        while True:
            await ws.send_json(snapshot()); await asyncio.sleep(1)
    except (WebSocketDisconnect, asyncio.TimeoutError): return
