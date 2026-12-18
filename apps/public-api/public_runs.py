"""Bounded synthetic incident runs, independent from the private operator workspace."""
import secrets
import tempfile
import threading
import time
from collections import deque
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from oncall import orchestrator
from oncall.proof import verify_proof


class Drill(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario_id: Literal["wrong-env-config", "null-pointer-deploy", "slow-query-regression",
                         "division-zero-crash", "memory-cache-leak", "bad-dependency-schema"]
    drill: Literal["none", "bad-patch", "rollback"] = "none"


def visible(run):
    # Only fixed synthetic service data can be returned. Exclude logs, paths and receipts.
    result = {k: run[k] for k in (
        "id", "scenario_id", "scenario_title", "service", "status", "started_at",
        "finished_at", "elapsed_seconds", "provider", "baseline", "alert_windows",
        "canary", "recovery", "rollback", "recovery_proof", "reference_proof",
        "replay", "latency_budget_ms", "repair", "after_tests", "policy_decision"
    ) if k in run}
    result["diagnosis"] = {k: v for k, v in run.get("diagnosis", {}).items() if k in
                           ("grade", "suspected_cause", "mode", "next_check", "proposed_fix")}
    result["timeline"] = [
        {"stage": e["stage"], "time": e["time"],
         "detail": "Review the recovery checks." if e["stage"] in ("ESCALATED", "ROLLBACK") else e["detail"]}
        for e in run["timeline"]
    ]
    if "proof_integrity" in run:
        result["proof_integrity"] = {"valid": run["proof_integrity"]["valid"]}
        result["proof_recomputed"] = {k: v for k, v in run["proof_recomputed"].items()
                                      if k in ("valid", "decision", "status")}
    return result


def router():
    api = APIRouter(prefix="/v1/public")
    lock = threading.Lock()
    jobs = {}
    starts = deque()
    # Each independent workspace lives only for this worker's lifetime.
    storage = tempfile.TemporaryDirectory(prefix="aegis-public-")

    @api.get("/capabilities")
    def capabilities():
        try:
            orchestrator.assert_enabled()
            enabled = True
        except PermissionError:
            enabled = False
        return {"synthetic_runs": enabled, "provider": "offline"}

    def worker(key, body, root):
        def progress(incident):
            row = visible(incident)
            with lock:
                jobs[key]["incident"] = row
        try:
            incident, folder = orchestrator.run_incident(
                body.scenario_id, output=root, provider="offline", sandbox="local",
                consent_external=False, allow_external=False, notify_n8n=False,
                simulate_bad_patch=body.drill == "bad-patch",
                simulate_rollback=body.drill == "rollback", on_event=progress,
            )
            progress(incident)
            with lock:
                jobs[key]["folder"] = folder
        except Exception:
            with lock:
                jobs[key]["error"] = "Run interrupted. Please try again."
        finally:
            with lock:
                jobs[key]["busy"] = False

    @api.post("/runs", status_code=202)
    def start(body: Drill):
        if not capabilities()["synthetic_runs"]:
            raise HTTPException(403, "Runs are disabled by the operator.")
        with lock:
            now = time.monotonic()
            while starts and now - starts[0] >= 60:
                starts.popleft()
            if any(job["busy"] for job in jobs.values()):
                raise HTTPException(409, "A synthetic run is active. Try again when it finishes.")
            if len(starts) >= 5:
                raise HTTPException(429, "Run limit reached. Try again in a minute.")
            if len(jobs) >= 12:
                jobs.pop(next(iter(jobs)))["temp"].cleanup()
            key = secrets.token_urlsafe(24)
            temp = tempfile.TemporaryDirectory(dir=storage.name)
            jobs[key] = dict(busy=True, incident=None, error=None, temp=temp)
            try:
                threading.Thread(target=worker, args=(key, body, Path(temp.name)), daemon=True).start()
            except RuntimeError:
                jobs.pop(key)["temp"].cleanup()
                raise HTTPException(503, "Worker unavailable.") from None
            starts.append(now)
        return {"job": key}

    @api.get("/runs/{key}")
    def status(key: str):
        with lock:
            if key not in jobs:
                raise HTTPException(404, "Run expired. Start another incident.")
            return {k: jobs[key][k] for k in ("busy", "incident", "error")}

    @api.get("/runs/{key}/proof")
    def proof(key: str):
        with lock:
            if key not in jobs or "folder" not in jobs[key]:
                raise HTTPException(404, "Proof expired or unavailable. Start another incident.")
            folder = jobs[key]["folder"]
            integrity = verify_proof(folder)
            result = orchestrator.recalculate(folder)
            return {"integrity": {"valid": integrity["valid"]},
                    "recomputed": {k: v for k, v in result.items() if k in ("valid", "decision", "status")}}

    return api
