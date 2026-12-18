"""Single-operator API. Use the cloud factory for hosted deployments."""
import os, secrets, threading, json, asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, HTTPException, Depends, Header, WebSocket, WebSocketDisconnect
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from oncall.workflow import execute
from oncall.review_session import ReviewSessions
REVIEWS = ReviewSessions()
from .pairing import browser
from oncall import orchestrator, fixture_runtime, docker_contract
from oncall.monitor import DemoMonitor, MonitorConflict, recompute_target_recovery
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
@asynccontextmanager
async def lifespan(app):
    try:
        yield
    finally:
        await asyncio.to_thread(shutdown_monitor)

HOSTED = os.environ.get("AEGIS_HOSTED") == "1"
app = FastAPI(title="Aegis Omega control API", version="0.1.0", lifespan=lifespan,
              openapi_url=None if HOSTED else "/openapi.json")
allowed_hosts = ["localhost", "127.0.0.1"]
allowed_hosts.extend([os.environ["AEGIS_PUBLIC_HOST"]] if HOSTED else ["testserver", "api"])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)


def require_enabled():
    try:
        orchestrator.assert_enabled()
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc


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

class IncidentRun(BaseModel):
    model_config=ConfigDict(extra="forbid")
    scenario_id: Literal["null-pointer-deploy","wrong-env-config","slow-query-regression","division-zero-crash","bad-dependency-schema","memory-cache-leak"]="null-pointer-deploy"
    provider: Literal["offline","auto","local","gemini","gemini-alt","ollama","docker-model"]="offline"
    sandbox: Literal["auto","docker","local","docker-ci"]="auto"
    # Older clients omit this field. Source rewrite rules cover the six seeded regressions.
    allow_fixture_fallback: bool=True
    allow_gemini_switch: bool=False
    consent_external: bool=False
    simulate_bad_patch: bool=False
    simulate_rollback: bool=False
    repo: str | None=None
    approve_pr: bool=False
    replay_candidate: bool=False
    allow_external: bool=False
    notify_n8n: bool=False

class PRPlanRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    repo: str
    target_path: str | None=None

class PRPublishRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    repo: str
    approve_sha256: str
    review_token: str = ""
    confirmation: str = ""
    allow_external: bool=False
    target_path: str | None=None

class NotifyRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    allow_external: bool=False
    force: bool=False

def auth(authorization: str=Header(default="")):
    if not secrets.compare_digest(authorization.encode(), ("Bearer "+TOKEN).encode()) and not browser.accepts(authorization):
        raise HTTPException(401,"Unauthorized")

def snapshot():
    with LOCK: state = json.loads(json.dumps(STATE))
    state["monitor"] = MONITOR.status()
    return state

def update(incident):
    with LOCK: STATE["incident"]=incident

class MonitorStart(BaseModel):
    model_config=ConfigDict(extra="forbid")
    scenario_id: Literal["null-pointer-deploy", "wrong-env-config", "division-zero-crash", "bad-dependency-schema"]="null-pointer-deploy"
    interval_seconds: float=Field(default=2, ge=0.25, le=60)
    consecutive_failures: int=Field(default=2, ge=2, le=10)


def claim_monitor():
    with LOCK:
        if STATE["busy"]: return False
        STATE.update(busy=True, incident=None, error=None)
        return True


def release_monitor():
    with LOCK: STATE["busy"]=False


MONITOR=DemoMonitor(RUNS, claim_monitor, release_monitor, update)


@app.post("/v1/monitor/start", dependencies=[Depends(auth)])
def monitor_start(body: MonitorStart):
    try: return MONITOR.start(body.scenario_id, body.interval_seconds, body.consecutive_failures)
    except MonitorConflict as exc: raise HTTPException(409, str(exc)) from None


@app.post("/v1/monitor/fault", dependencies=[Depends(auth)])
def monitor_fault():
    require_enabled()
    try: return MONITOR.inject_fault()
    except MonitorConflict as exc: raise HTTPException(409, str(exc)) from None


@app.get("/v1/monitor/status", dependencies=[Depends(auth)])
def monitor_status(compact: bool=False): return MONITOR.status(compact=compact)


@app.post("/v1/monitor/stop", dependencies=[Depends(auth)])
def monitor_stop(): return MONITOR.stop()


def shutdown_monitor():
    MONITOR.stop()
    if MONITOR.thread: MONITOR.thread.join(timeout=60)


def worker(body):
    try:
        result,_=execute(RUNS,ai=body.gemini,bad_patch=body.scenario=="bad-patch",postdeploy_fault=body.scenario=="rollback",insufficient_traffic=body.scenario=="low-traffic",latency_fault=body.scenario=="latency",on_event=update,ai_mode=body.provider or ("gemini" if body.gemini else "offline"),consent_external=body.consent_external)
        update(result)
    except Exception as exc:
        with LOCK: STATE["error"]=type(exc).__name__
    finally:
        with LOCK: STATE["busy"]=False

def incident_worker(body:IncidentRun):
    try:
        result,_=orchestrator.run_incident(
            body.scenario_id,
            output=RUNS,
            provider=body.provider,
            consent_external=body.consent_external,
            sandbox=body.sandbox,
            hosted=HOSTED,
            allow_fixture_fallback=body.allow_fixture_fallback,
            allow_gemini_switch=body.allow_gemini_switch,
            simulate_bad_patch=body.simulate_bad_patch,
            simulate_rollback=body.simulate_rollback,
            repo=body.repo,
            keploy_command="candidate" if body.replay_candidate else None,
            allow_external=body.allow_external,
            notify_n8n=body.notify_n8n,
            on_event=update,
        )
        update(result)
    except Exception as exc:
        with LOCK: STATE["error"]=type(exc).__name__
    finally:
        with LOCK: STATE["busy"]=False

class BenchmarkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["offline", "ollama"] = "offline"


def benchmark_worker(provider):
    def progress(done, total, label):
        with LOCK:
            STATE["benchmark_progress"] = dict(provider=provider, done=done, total=total, label=label)
    try:
        orchestrator.run_benchmark(output=RUNS,provider=provider,sandbox="auto",progress=progress,hosted=HOSTED)
    except Exception as exc:
        with LOCK: STATE["error"]=type(exc).__name__
    finally:
        with LOCK:
            STATE["busy"]=False
            STATE.pop("benchmark_progress", None)

@app.get("/health")
def health(): return {"status":"ok","scope":"local-demo"}

@app.get("/v1/ai/providers",dependencies=[Depends(auth)])
def providers():
    return {key: value for key, value in gateway.readiness().items() if key not in gateway.CLOUD}


@app.get("/v1/verification/options", dependencies=[Depends(auth)])
def verification_options():
    return {"docker": docker_setup(), "checks": fixture_runtime.coverage(), "hosted": HOSTED}


def validate_options(body):
    if HOSTED and (body.provider in gateway.CLOUD or body.consent_external or body.allow_gemini_switch):
        raise HTTPException(400, "Cloud inference is disabled for this deployment.")
    if body.provider in fixture_runtime.ENGINES and not gateway.readiness()[body.provider]:
        raise HTTPException(409, "This model runtime is disabled. Select Auto, Local or Offline.")
    if body.sandbox == "docker":
        setup = docker_setup()
        if not setup["ready"]:
            raise HTTPException(409, setup["message"])
    if body.sandbox == "docker-ci":
        checked = fixture_runtime.coverage().get("docker", {}).get("scenarios", [])
        if body.simulate_bad_patch or body.scenario_id not in checked:
            raise HTTPException(409, "No matching Docker CI digest. Select Auto or the local interpreter.")
    if body.provider != "offline" and not body.allow_fixture_fallback:
        if not gateway.readiness()[body.provider] or (HOSTED and body.provider == "local" and not any(
                gateway.readiness()[key] for key in fixture_runtime.ENGINES)):
            raise HTTPException(409, "Strict mode requires a live provider on this API worker.")

@app.get("/v1/ai/setup",dependencies=[Depends(auth)])
def provider_setup():
    if HOSTED:
        return {}
    result = {}
    for name in gateway.CLOUD:
        try:
            cfg = gateway.config(name)
            result[name] = {"configured":True,"model":cfg.model}
        except gateway.AIError as exc:
            result[name] = {"configured":False,"reason":str(exc)}
    if result["gemini"].get("model") and result["gemini"].get("model") == result["gemini-alt"].get("model"):
        result["gemini-alt"] = {"configured":False,"reason":"Choose a different fallback model."}
    return result


class CloudProbe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["gemini","gemini-alt"]
    consent_external: bool = False


@app.post("/v1/ai/test-gemini",dependencies=[Depends(auth)])
def check_gemini(body:CloudProbe):
    if HOSTED:
        raise HTTPException(404, "Cloud inference is disabled.")
    if not body.consent_external:
        raise HTTPException(400,"Consent required for a fixed cloud test prompt")
    with LOCK:
        if STATE["busy"]:
            raise HTTPException(409,"Wait for the active run to finish")
    if not gateway.SLOTS.acquire(blocking=False):
        raise HTTPException(409,"AI gateway busy")
    try:
        entry = provider_setup()[body.provider]
        if not entry["configured"]:
            return {"ok":False,"message":entry["reason"]}
        cfg = gateway.config(body.provider)
        value,_ = gateway.call(cfg, 'Return exactly this JSON object {"ready":true}')
        if value.get("ready") is not True:
            return {"ok":False,"message":"Unexpected response format. Retry the generation check."}
        return {"ok":True,"message":cfg.model+" returned valid JSON."}
    except gateway.AIError as exc:
        reason = gateway.scrub(str(exc))[:240]
        for code,hint in [("400","Check the key and request format."),("401","Check the API key."),("403","Check project permissions."),("404","Model unavailable. Try the other Gemini model."),("429","Quota or rate limit reached. Retry later.")]:
            if "HTTP "+code in reason:
                reason = "HTTP "+code+" — "+hint
                break
        return {"ok":False,"message":reason}
    finally:
        gateway.SLOTS.release()


@app.get("/v1/verification/docker",dependencies=[Depends(auth)])
def docker_setup():
    if docker_contract.configured():
        return {"ready": True, "mode": "hosted",
                "message": "The Docker worker runs both contract tests for this incident. A cold start may take a minute."}
    info = orchestrator.doctor()
    ready = bool(info["docker_ready"] and info["image_ready"])
    return {"ready":ready,"message":"Docker contract runner ready" if ready else
            "Start Docker Desktop with Linux containers." if not info["docker_ready"] else
            "Run docker pull python:3.12-slim, then check again."}


@app.post("/v1/ai/test-ollama",dependencies=[Depends(auth)])
def test_ollama_connection():
    """One fixed loopback request with no incident data or uploaded code."""
    with LOCK:
        if STATE["busy"]:
            raise HTTPException(409, "Wait for the active run to finish")
    if not gateway.SLOTS.acquire(blocking=False):
        raise HTTPException(409, "AI gateway busy")
    try:
        cfg = gateway.config("ollama")
        wait = gateway.cooldown(("ollama", cfg.model))
        if wait > 0:
            return {"ok":False, "message":f"Temporary cooldown. Retry after {int(wait)+1} seconds."}
        item = gateway.probe_local()["ollama"]
        if item["state"] == "UNREACHABLE":
            return {"ok":False, "message":"Open Ollama and check that 127.0.0.1:11434/api/tags responds."}
        if item["state"] != "MODEL_LISTED":
            return {"ok":False, "message":f"Model {cfg.model} is missing from the local inventory. Check ollama list."}
        value, _ = gateway.call(cfg, 'Return exactly this JSON object {"ready":true}', local_format="json")
        if value.get("ready") is not True:
            return {"ok":False, "message":"Model responded but failed the requested JSON format."}
        return {"ok":True, "message":f"{cfg.model} returned valid JSON. Run a new checkout incident to test repair."}
    except gateway.AIError as exc:
        return {"ok":False, "message":gateway.scrub(str(exc))[:360]}
    finally:
        gateway.SLOTS.release()


@app.post("/v1/ai/analyze",dependencies=[Depends(auth)])
def analyze(body:Analysis):
    if body.provider in gateway.CLOUD and not body.consent_external: raise HTTPException(400,"External evidence transmission requires explicit consent")
    try:
        if HOSTED:
            if body.consent_external or body.provider in gateway.CLOUD:
                raise HTTPException(400, "Only local providers are enabled.")
            if body.provider in ("local", "auto") and not any(gateway.readiness()[k] for k in fixture_runtime.ENGINES):
                return fixture_runtime.diagnose(gateway.clean_evidence(body.evidence))
        return gateway.analyze(body.evidence,body.provider,consent=body.consent_external)
    except ValueError as exc: raise HTTPException(400,str(exc)) from None
    except gateway.AIError as exc: raise HTTPException(502,str(exc)) from None

@app.get("/v1/state",dependencies=[Depends(auth)])
def state(): return snapshot()

@app.post("/v1/runs",status_code=202,dependencies=[Depends(auth)])
def run(body:Run):
    require_enabled()
    if HOSTED and (body.gemini or body.provider in gateway.CLOUD or body.consent_external):
        raise HTTPException(400, "Cloud inference is disabled.")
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

@app.get("/v1/scenarios",dependencies=[Depends(auth)])
def scenarios():
    return orchestrator.list_scenarios()

@app.post("/v1/incidents/run",status_code=202,dependencies=[Depends(auth)])
def run_orchestrated(body:IncidentRun):
    require_enabled()
    if body.simulate_bad_patch and body.simulate_rollback:
        raise HTTPException(400, "Choose only one fault drill")
    validate_options(body)
    if body.provider in gateway.CLOUD and not body.consent_external:
        raise HTTPException(400,"External evidence transmission requires explicit consent")
    if body.approve_pr:
        raise HTTPException(400,"Use the PR approval endpoint with the reviewed SHA-256 after recovery")
    if body.notify_n8n and not body.allow_external:
        raise HTTPException(400,"External publication/notification requires allow_external consent")
    with LOCK:
        if STATE["busy"]: raise HTTPException(409,"Run already active")
        STATE.update(busy=True,incident=None,error=None)
    try: threading.Thread(target=incident_worker,args=(body,),daemon=True).start()
    except Exception:
        with LOCK: STATE["busy"]=False
        raise
    return {"accepted":True,"scenario_id":body.scenario_id,"scope":"local seeded fault-injection orchestrator"}

@app.get("/v1/benchmark",dependencies=[Depends(auth)])
def get_benchmark():
    path=RUNS/"benchmark-latest.json"
    if not path.is_file(): return {"available":False}
    try:
        report=json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(report,dict) or not isinstance(report.get("runs"),list):
            raise ValueError("Invalid report")
    except (ValueError,OSError):
        return {"available":False,"error":"Unreadable benchmark. Run the benchmark again."}
    return {**report,"available":True}

@app.post("/v1/benchmark",status_code=202,dependencies=[Depends(auth)])
def start_benchmark(body: BenchmarkRequest = BenchmarkRequest()):
    require_enabled()
    if body.provider == "ollama" and not gateway.readiness()["ollama"]:
        raise HTTPException(409, "This benchmark requires a live Ollama runtime.")
    with LOCK:
        if STATE["busy"]: raise HTTPException(409,"Run already active")
        STATE.update(busy=True,error=None)
    try: threading.Thread(target=benchmark_worker,args=(body.provider,),daemon=True).start()
    except Exception:
        with LOCK: STATE["busy"]=False
        raise
    return {"accepted":True,"provider":body.provider,"scope":"local controlled benchmark"}

@app.post("/v1/incidents/{incident_id}/pr/plan",dependencies=[Depends(auth)])
def plan_pr(incident_id:str,body:PRPlanRequest):
    try:
        plan,incident=orchestrator.plan_incident_pr(incident_id,body.repo,runs_dir=RUNS,target_path=body.target_path)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from None
    with LOCK:
        if isinstance(STATE.get("incident"),dict) and STATE["incident"].get("id")==incident_id:
            STATE["incident"]=incident
    return {"plan":plan,"incident":incident,"review_token":REVIEWS.issue(incident_id, plan)}

@app.post("/v1/incidents/{incident_id}/pr",dependencies=[Depends(auth)])
def publish_pr(incident_id:str,body:PRPublishRequest):
    require_enabled()
    if not body.allow_external:
        raise HTTPException(400,"External Draft PR publication requires allow_external consent")
    try:
        REVIEWS.consume(incident_id,body.repo,body.approve_sha256,body.review_token,body.confirmation)
        receipt,incident=orchestrator.publish_incident_pr(
            incident_id,body.repo,body.approve_sha256,allow_external=True,runs_dir=RUNS,target_path=body.target_path
        )
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from None
    with LOCK:
        if isinstance(STATE.get("incident"),dict) and STATE["incident"].get("id")==incident_id:
            STATE["incident"]=incident
    return {"receipt":receipt,"incident":incident}

@app.post("/v1/incidents/{incident_id}/notify",dependencies=[Depends(auth)])
def notify_run(incident_id:str,body:NotifyRequest):
    if not body.allow_external:
        raise HTTPException(400,"External n8n/Slack notification requires allow_external consent")
    try:
        receipt,incident=orchestrator.notify_incident(incident_id,allow_external=True,force=body.force,runs_dir=RUNS)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from None
    with LOCK:
        if isinstance(STATE.get("incident"),dict) and STATE["incident"].get("id")==incident_id:
            STATE["incident"]=incident
    return {"receipt":receipt,"incident":incident}

@app.get("/v1/history",dependencies=[Depends(auth)])
def history(status: str | None=None, service: str | None=None, scenario_id: str | None=None):
    return read_history(RUNS, status, service, scenario_id)


def read_history(root, status=None, service=None, scenario_id=None):
    rows=[]
    for p in sorted(root.glob("*/incident.json"),key=lambda p:p.stat().st_mtime,reverse=True):
        if p.is_symlink() or not p.resolve().is_relative_to(root): continue
        try: row=json.loads(p.read_text(encoding="utf-8"))
        except (OSError,ValueError): continue
        if not isinstance(row,dict): continue
        if any(value is not None and row.get(key)!=value for key,value in (("status",status),("service",service),("scenario_id",scenario_id))): continue
        row["proof_integrity"] = verify_proof(p.parent)
        row["proof_recomputed"] = orchestrator.recalculate(p.parent)
        rows.append(row)
        if len(rows)>=30: break
    return rows

@app.get("/v1/proofs/{incident_id}",dependencies=[Depends(auth)])
def proof(incident_id:str):
    return read_proof(RUNS, incident_id)


def read_proof(root, incident_id):
    import re
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}",incident_id): raise HTTPException(400,"Invalid incident ID")
    folder=(root/incident_id).resolve()
    if not folder.is_relative_to(root) or not folder.is_dir(): raise HTTPException(404,"Incident not found")
    integrity=verify_proof(folder)
    result={"integrity":integrity,"recomputed":domain("domains.09-verification.evidence-integrity.recompute").recalculate(folder)}
    if integrity["valid"]:
        try:
            incident=json.loads((folder/"incident.json").read_text(encoding="utf-8"))
            result["target_recovery"]=recompute_target_recovery(incident)
        except (OSError, ValueError, AttributeError):
            result["target_recovery"]={"valid":False,"passed":False,"decision":"INCONCLUSIVE"}
    else:
        result["target_recovery"]={"valid":False,"passed":False,"decision":"INCONCLUSIVE","reason":"Bundle integrity failed"}
    return result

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

# Reuse the local evidence/repository engines under the authenticated control API.
from importlib import import_module as _import_module
app.include_router(_import_module('apps.public-api.operator_tools').operator_router(auth))

@app.get("/v1/rehearsal", dependencies=[Depends(auth)])
def rehearsal():
    """Read-only, separate from live history. Recheck the packaged samples on demand."""
    from evaluation.replay import verify
    try:
        runs = verify(ROOT / "demo" / "verified-runs")
        return [{"id": r["id"], "title": r["scenario_title"], "status": r["status"],
                 "elapsed": r["elapsed_seconds"], "candidate": r["canary"]["candidate"],
                 "reference": r["canary"]["reference"], "rollback": r.get("rollback"),
                 "budget": r["latency_budget_ms"], "gates": r["recovery_proof"]["gates"],
                 "diff": r["repair"]["diff"], "cause": r["diagnosis"]["suspected_cause"]}
                for r in runs]
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise HTTPException(409, "Saved rehearsal failed verification. Check the original archive.") from exc


@app.get("/v1/public/replay")
def public_replay():
    # No operator state, logs or credentials. Only the seven bundled fixtures.
    from evaluation.public_demo import snapshot
    try:
        return JSONResponse({"schema": 1, "recordings": snapshot()},
                            headers={"Cache-Control": "no-store"})
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(409, "Recording verification failed") from None
