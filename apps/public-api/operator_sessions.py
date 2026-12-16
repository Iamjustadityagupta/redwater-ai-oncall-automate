"""Short-lived hosted operator sessions. No shared history, owner token or publication routes."""
import re
import secrets
import tempfile
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from . import main as api
from .operator_tools import operator_router
from oncall import orchestrator
from oncall.monitor import DemoMonitor, MonitorConflict

# The hosted worker runs in a single process. Caps include all visitors combined.
WORKERS = threading.BoundedSemaphore(2)
MONITORS = threading.BoundedSemaphore(2)
IDLE = 30 * 60
LIFETIME = 2 * 60 * 60


class Workspace:
    def __init__(self):
        self.temp = tempfile.TemporaryDirectory(prefix="aegis-operator-")
        self.root = Path(self.temp.name)
        self.created = self.touched = time.monotonic()
        self.lock = threading.RLock()
        self.state = dict(busy=False, incident=None, error=None)
        self.benchmark = {"available": False}
        self.monitor = DemoMonitor(self.root, self.claim, self.release, self.update)
        self.monitor_lease = None
        self.starts = 0
        self.accepted = {}
        self.inflight = 0

    def claim(self, wait=0):
        with self.lock:
            if self.state["busy"] or not WORKERS.acquire(timeout=wait):
                return False
            self.state.update(busy=True, incident=None, error=None)
            return True

    def release(self):
        with self.lock:
            self.state["busy"] = False
            self.state.pop("benchmark_progress", None)
            self.touched = time.monotonic()
            WORKERS.release()

    def update(self, incident):
        with self.lock:
            self.state["incident"] = incident

    def run(self, action, cost=1, *, key="", payload=None):
        api.require_enabled()
        if key and not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", key):
            raise HTTPException(400, "Invalid submission ID.")
        with self.lock:
            if key in self.accepted:
                if self.accepted[key] != payload:
                    raise HTTPException(409, "Submission ID was already used for a different job.")
                return {"accepted": True, "replayed": True}
            if self.starts + cost > 35:
                raise HTTPException(429, "Session run limit reached. Start a new session.")
            if self.state["busy"]:
                raise HTTPException(409, "A job is already running in this session.")
            # Wait briefly for another session to free a worker. Never queue a duplicate in this one.
            if not self.claim(wait=8):
                raise HTTPException(503, "Both workers are busy. Retry in a few seconds.")
            self.starts += cost
            if key:
                self.accepted[key] = payload

        def work():
            try:
                action()
            except Exception as error:
                with self.lock:
                    self.state["error"] = f"Run interrupted ({type(error).__name__}). Retry the incident."
            finally:
                self.release()
        try:
            threading.Thread(target=work, daemon=True).start()
        except RuntimeError:
            with self.lock:
                self.accepted.pop(key, None)
                self.starts -= cost
                self.release()
            raise HTTPException(503, "Worker unavailable.") from None
        return {"accepted": True}

    def run_incident(self, body):
        # Explicit parameters only. The owner workspace and all outbound actions
        # are inaccessible even if a client submits hand-written JSON.
        incident, _ = orchestrator.run_incident(
            body.scenario_id, output=self.root, provider=body.provider,
            sandbox=body.sandbox, consent_external=False, hosted=True,
            simulate_bad_patch=body.simulate_bad_patch,
            simulate_rollback=body.simulate_rollback,
            allow_fixture_fallback=body.allow_fixture_fallback,
            allow_gemini_switch=body.allow_gemini_switch,
            repo=None, allow_external=False, notify_n8n=False, on_event=self.update,
        )
        self.update(incident)

    def run_benchmark(self, provider):
        def progress(done, total, label):
            with self.lock:
                self.state["benchmark_progress"] = dict(done=done, total=total, label=label, provider=provider)
        report = orchestrator.run_benchmark(self.root, provider=provider, sandbox="local", progress=progress, hosted=True)
        for row in [*report["runs"], report["rollback_safety_drill"]]:
            row.pop("folder", None)
        self.benchmark = {**report, "available": True}

    def start_monitor(self, body):
        api.require_enabled()
        with self.lock:
            if self.monitor_lease or not MONITORS.acquire(blocking=False):
                raise HTTPException(409, "Monitoring is already in use. Stop a monitor or try again shortly.")
            self.monitor_lease = threading.Timer(180, self.stop_monitor)
            self.monitor_lease.daemon = True
        try:
            status = self.monitor.start(body.scenario_id, max(1, body.interval_seconds), body.consecutive_failures)
            self.monitor_lease.start()
            return status
        except Exception:
            self.stop_monitor()
            raise HTTPException(409, "Could not start the synthetic service.") from None

    def stop_monitor(self):
        with self.lock:
            lease, self.monitor_lease = self.monitor_lease, None
        if lease:
            lease.cancel()
            MONITORS.release()
        return self.monitor.stop()


def operator_sessions():
    sessions = {}
    lock = threading.Lock()
    starts, tools = deque(), deque()

    def limit(queue, count):
        now = time.monotonic()
        while queue and queue[0] <= now - 60:
            queue.popleft()
        if len(queue) >= count:
            raise HTTPException(429, "The worker is busy. Retry in one minute.")
        queue.append(now)

    def expired(ws, now):
        return now - ws.touched > IDLE or now - ws.created > LIFETIME

    def collect():
        with lock:
            now = time.monotonic()
            stale = [key for key, ws in sessions.items()
                     if expired(ws, now) and not ws.inflight and not ws.state["busy"]
                     and not (ws.monitor.thread and ws.monitor.thread.is_alive())]
            dead = [sessions.pop(key) for key in stale]
        for ws in dead:
            ws.stop_monitor()
            ws.temp.cleanup()

    @asynccontextmanager
    async def lifetime(_app):
        stop = threading.Event()
        def clean():
            while not stop.wait(60):
                collect()
        threading.Thread(target=clean, daemon=True).start()
        try:
            yield
        finally:
            stop.set()
            for ws in list(sessions.values()):
                ws.stop_monitor()

    router = APIRouter(prefix="/v1/operator", lifespan=lifetime)

    @router.post("/session")
    def connect():
        collect()
        with lock:
            if len(sessions) >= 96:
                raise HTTPException(503, "All workspaces are active. Please retry later.")
            key = secrets.token_urlsafe(32)
            sessions[key] = Workspace()
        # Bootstrap small, public metadata in the same response so initial
        # connection does not depend on five additional network round trips.
        return {"session": key, "scope": "operator", "external_actions": False,
                "providers": api.providers(), "options": api.verification_options(),
                "scenarios": [{k:v for k,v in row.items() if k != "path"} for row in api.scenarios()]}

    def active(request: Request, authorization: str = Header(default="")):
        with lock:
            key = authorization[7:] if authorization.startswith("Bearer ") else ""
            ws = sessions.get(key)
            now = time.monotonic()
            if not ws or expired(ws, now):
                raise HTTPException(401, "Operator session expired.")
            if request.method == "POST":
                if request.url.path.endswith(("/incidents/run", "/benchmark", "/monitor/start")):
                    limit(starts, 10)
                elif not request.url.path.endswith("/monitor/stop"):
                    limit(tools, 24)
            ws.touched = now
            ws.inflight += 1
        try:
            yield ws
        finally:
            with lock:
                ws.inflight -= 1

    @router.get("/state")
    def state(ws=Depends(active)):
        with ws.lock:
            return dict(ws.state)

    @router.get("/scenarios")
    def scenarios(ws=Depends(active)):
        return [{k: v for k, v in row.items() if k != "path"} for row in api.scenarios()]

    @router.get("/history")
    def history(ws=Depends(active)):
        return api.read_history(ws.root)

    @router.get("/proofs/{incident_id}")
    def proof(incident_id: str, ws=Depends(active)):
        if not re.fullmatch(r"[a-f0-9]{12}", incident_id):
            raise HTTPException(404, "Unknown incident.")
        return api.read_proof(ws.root, incident_id)

    @router.post("/incidents/run", status_code=202)
    def start(body: api.IncidentRun, ws=Depends(active), idempotency_key: str = Header(default="")):
        if body.repo is not None or body.allow_external or body.notify_n8n or body.approve_pr or body.replay_candidate:
            raise HTTPException(403, "Owner access is required for external actions.")
        if body.simulate_bad_patch and body.simulate_rollback:
            raise HTTPException(400, "Choose only one failure drill.")
        if body.provider in api.gateway.CLOUD or body.consent_external or body.allow_gemini_switch:
            raise HTTPException(400, "Only local providers are enabled.")
        api.validate_options(body)
        return ws.run(lambda: ws.run_incident(body), key=idempotency_key, payload=body)

    @router.get("/benchmark")
    def benchmark(ws=Depends(active)):
        return ws.benchmark

    @router.post("/benchmark", status_code=202)
    def start_benchmark(body: api.BenchmarkRequest, ws=Depends(active), idempotency_key: str = Header(default="")):
        return ws.run(lambda: ws.run_benchmark(body.provider), cost=7, key=idempotency_key, payload=body)

    @router.post("/monitor/start")
    def monitor_start(body: api.MonitorStart, ws=Depends(active)):
        return ws.start_monitor(body)

    @router.post("/monitor/fault")
    def fault(ws=Depends(active)):
        api.require_enabled()
        try:
            return ws.monitor.inject_fault()
        except MonitorConflict as exc:
            raise HTTPException(409, str(exc)) from None

    @router.post("/monitor/stop")
    def stop_monitor(ws=Depends(active)):
        return ws.stop_monitor()

    @router.get("/monitor/status")
    def monitor_status(compact: bool = False, ws=Depends(active)):
        return ws.monitor.status(compact=compact)

    # Reuse the bounded intake, scan, diagnostics and model checks only.
    router.include_router(operator_router(active, prefix=""))
    for method, path, handler in [
        ("GET", "/ai/providers", api.providers),
        ("GET", "/ai/setup", api.provider_setup),
        ("POST", "/ai/test-ollama", api.test_ollama_connection),
        ("GET", "/verification/options", api.verification_options),
        ("GET", "/verification/docker", api.docker_setup),
        ("POST", "/ai/analyze", api.analyze),
    ]:
        router.add_api_route(path, handler, methods=[method], dependencies=[Depends(active)])
    return router
