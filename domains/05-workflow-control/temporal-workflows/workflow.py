"""End-to-end controlled incident. No arbitrary uploaded code is executed."""
import difflib
import hashlib
import json
import math
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

from oncall.evidence import collect
from oncall import safe_runner
from oncall.providers import gemini_diagnose
from oncall.report import render
from oncall.runner import ROOT, child_env, verify
from oncall.policy import evaluate_repair, recovery_gate
from oncall.proof import AuditTrail, seal
from packages.domain_loader import domain
investigate = domain("domains.04-agentic-intelligence.orchestrator.investigation_graph").investigate
alert_windows = domain("domains.02-incident-intelligence.slo-burn-rate.engine").alert_windows
patch_fixture = domain("domains.07-remediation.known-runbook-executor.engine").patch_fixture
assert_enabled = domain("domains.06-trust-and-security.emergency-kill-switch.engine").assert_enabled
candidate_slot = domain("domains.08-deployment-and-recovery.traffic-management.engine").candidate_slot
rollback_status = domain("domains.08-deployment-and-recovery.rollback-controller.engine").rollback_status


OLD = 'quantity = item["quantity"]  # INCIDENT: optional quantity should default to 1'
NEW = 'quantity = item.get("quantity", 1)  # Missing quantity means one item'
REPLAY = {"items": [{"unit_price_cents": 250}]}


def now():
    return datetime.now(timezone.utc).isoformat()


def request(port, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data,
                                 headers={"Content-Type": "application/json"})
    try:
        response = urllib.request.urlopen(req, timeout=3)
    except urllib.error.HTTPError as exc:
        response = exc
    with response:
        raw = response.read().decode()
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            body = raw
        return response.status, body


class Service:
    def __init__(self, path, log, revision, response_delay_ms=0):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self.process = subprocess.Popen(
            [*safe_runner.command(path), "--port", str(self.port),
             "--log", str(log), "--revision", revision,
             "--response-delay-ms", str(response_delay_ms)], env=child_env(),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if self.process.poll() is not None:
                    raise RuntimeError("Service exited during startup")
                try:
                    code, body = request(self.port, "/health")
                    if code == 200 and body.get("revision") == revision:
                        return
                except (OSError, urllib.error.URLError) as exc:
                    reason = getattr(exc, "reason", exc)
                    if isinstance(reason, PermissionError):
                        raise RuntimeError("Local HTTP blocked by operating-system or sandbox network permissions") from exc
                time.sleep(.05)
            raise RuntimeError("Service did not become ready")
        except Exception:
            self.stop()
            raise

    def stop(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)


def probe(port, index):
    payload = REPLAY if index % 2 == 0 else {"items": [{"unit_price_cents": 250, "quantity": 2}]}
    expected = 250 if index % 2 == 0 else 500
    started = time.perf_counter()
    try:
        code, body = request(port, "/checkout", payload)
    except (OSError, urllib.error.URLError):
        code, body = 599, {}
    return {"status": code, "correct_total": code == 200 and isinstance(body, dict) and body.get("total_cents") == expected,
            "latency_ms": round((time.perf_counter() - started) * 1000, 3)}


def summarize(results, elapsed):
    latencies = sorted(r["latency_ms"] for r in results)
    count = len(results)
    errors = sum(r["status"] >= 500 for r in results)
    return {"requests": count, "server_errors": errors,
            "correct_responses": sum(r["correct_total"] for r in results),
            "error_rate": errors / count if count else None,
            "observation_seconds": round(elapsed, 3),
            "p95_latency_ms": latencies[math.ceil(.95 * count)-1] if count else None,
            "latency_samples": count, "throughput_rps": round(count/elapsed, 2) if elapsed > 0 else 0}


def measure(port, count=10, delay=.02):
    results = []
    started = time.monotonic()
    for index in range(count):
        results.append(probe(port, index))
        time.sleep(delay)
    return summarize(results, time.monotonic() - started)


def canary(candidate_port, reference_port, candidate_requests=30):
    """Route 20% of generated requests to the candidate; never touches real traffic."""
    candidate, reference = [], []
    started = time.monotonic()
    for index in range(candidate_requests * 5):
        assert_enabled()
        if candidate_slot(index):
            candidate.append(probe(candidate_port, len(candidate)))
        else:
            reference.append(probe(reference_port, len(reference)))
        time.sleep(.01)
    elapsed = time.monotonic() - started
    return {"candidate": summarize(candidate, elapsed), "reference": summarize(reference, elapsed),
            "candidate_share": .2, "routing": "Local sequential synthetic traffic driver",
            "raw_samples": {"candidate": candidate, "reference": reference}}


def execute(output, docker=False, ai=False, bad_patch=False, postdeploy_fault=False, on_event=None,
            insufficient_traffic=False, latency_fault=False, ai_mode=None, consent_external=False):
    from packages.local_config import load_local_env
    load_local_env()
    gateway = domain("domains.04-agentic-intelligence.model-gateway.omega_ai")
    if ai_mode is not None and ai_mode not in gateway.MODES: raise ValueError("Unknown AI mode")
    if ai_mode in gateway.CLOUD and consent_external is not True: raise ValueError("External evidence consent required")
    external = (lambda evidence: gateway.analyze(evidence, ai_mode, consent=consent_external)) if ai_mode not in (None, "offline") else (gemini_diagnose if ai and ai_mode is None else None)
    output = Path(output).resolve()
    incident_id = uuid.uuid4().hex[:12]
    folder = output / incident_id
    folder.mkdir(parents=True, exist_ok=False)
    audit = AuditTrail(folder / "audit.jsonl")
    incident = {"id": incident_id, "status": "RUNNING", "started_at": now(),
                "mode": f"controlled fixture repair; {ai_mode} advisory diagnosis" if ai_mode not in (None, "offline") else ("controlled fixture repair; Gemini diagnosis only" if external else "deterministic fixture repair; no AI calls"),
                "execution": "Only bundled trusted fixture code runs locally. Imported evidence is never executed.",
                "timeline": []}
    db = sqlite3.connect(output / "incidents.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS incidents (id TEXT PRIMARY KEY, status TEXT NOT NULL, document TEXT NOT NULL)")

    def event(stage, detail):
        incident["timeline"].append({"time": now(), "stage": stage, "detail": detail})
        audit.append(incident["timeline"][-1])
        db.execute("INSERT OR REPLACE INTO incidents VALUES (?, ?, ?)",
                   (incident_id, incident["status"], json.dumps(incident)))
        db.commit()
        if on_event:
            on_event(json.loads(json.dumps(incident)))
        print(f"[{stage}] {detail}")

    active = None
    reference_service = None
    started = time.monotonic()
    try:
        broken_source = (ROOT / "demo" / "microservice-application" / "app.py").read_text(encoding="utf-8")
        if broken_source.count(OLD) != 1:
            raise RuntimeError("Controlled fixture does not match the supported repair rule")
        healthy_source = broken_source.replace(OLD, NEW)
        for name, source in (("healthy", healthy_source), ("broken", broken_source)):
            (folder / name).mkdir()
            (folder / name / "app.py").write_bytes(source.encode())
        active = Service(folder / "healthy" / "app.py", folder / "baseline.jsonl", "known-good")
        incident["baseline"] = measure(active.port)
        if incident["baseline"]["correct_responses"] != 10:
            raise RuntimeError("Baseline is not healthy")
        event("BASELINE", "10 valid checkout requests passed")
        active.stop()
        active = Service(folder / "broken" / "app.py", folder / "failure.jsonl", "bad-deploy")
        event("FAULT_INJECTED", "Deployed bundled missing-quantity regression")
        incident["alert_windows"] = [measure(active.port), measure(active.port)]
        failure_status, _ = request(active.port, "/checkout", REPLAY)
        if failure_status != 500:
            raise RuntimeError("Missing failing checkout request")
        if not alert_windows(incident["alert_windows"]):
            raise RuntimeError("Failure did not meet the two-window demo alert threshold")
        incident["failure_metrics"] = request(active.port, "/metrics")[1]
        event("DETECTED", "Error rate >=20% in two consecutive 10-request windows; opened one incident")
        (folder / "recent-change.diff").write_text("".join(difflib.unified_diff(
            healthy_source.splitlines(True), broken_source.splitlines(True),
            fromfile="known-good/app.py", tofile="bad-deploy/app.py")), encoding="utf-8")
        # Diff is included separately with a supported text extension for evidence import.
        (folder / "recent-change.txt").write_text((folder / "recent-change.diff").read_text(), encoding="utf-8")
        evidence = collect(folder, ["failure.jsonl", "broken/app.py", "recent-change.txt"])
        (folder / "evidence.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        incident["evidence"] = [{k: v for k, v in e.items() if k != "text"} for e in evidence["records"]]
        investigation = investigate(evidence, incident["alert_windows"], external)
        incident["investigation"] = investigation
        incident["diagnosis"] = investigation["diagnosis"]
        event("DIAGNOSED", "Evidence-linked investigation completed; only approved fixture repair is executable")
        review = incident["diagnosis"].get("ai_review", {})
        for attempt in review.get("attempts", []):
            event("AI_ROUTE", f"{attempt['provider']}: {attempt['status']}" + (" — " + attempt['reason'] if 'reason' in attempt else ''))
        assert_enabled()
        contract = (ROOT / "tests" / "protected_contract" / "verify_contract.py").read_bytes()
        (folder / "verification-contract.py").write_bytes(contract)
        incident["verification_contract_sha256"] = hashlib.sha256(contract).hexdigest()
        incident["before_tests"] = verify(folder / "broken" / "app.py", docker)
        if incident["before_tests"]["passed"] or "KeyError" not in incident["before_tests"].get("stdout", ""):
            raise RuntimeError("Expected regression was not reproduced; runner may be unavailable")
        event("REPRODUCED", "Protected contract failed on missing quantity before patch")
        candidate = folder / "candidate"
        candidate.mkdir()
        repaired = broken_source if bad_patch else patch_fixture(broken_source, OLD, NEW)
        (candidate / "app.py").write_bytes(repaired.encode())
        (folder / "repair.diff").write_text("".join(difflib.unified_diff(
            broken_source.splitlines(True), repaired.splitlines(True), fromfile="a/app.py", tofile="b/app.py")), encoding="utf-8")
        incident["repair"] = {"kind": "predefined one-line fixture patch", "sha256": hashlib.sha256(repaired.encode()).hexdigest(),
                              "diff": (folder / "repair.diff").read_text(), "model_generated": False}
        incident["after_tests"] = verify(candidate / "app.py", docker)
        if hashlib.sha256((ROOT / "tests" / "protected_contract" / "verify_contract.py").read_bytes()).hexdigest() != incident["verification_contract_sha256"]:
            raise RuntimeError("Protected verification contract changed during the incident")
        if not incident["after_tests"]["passed"]:
            incident["status"] = "ESCALATED"
            event("ESCALATED", "Candidate failed verification; deployment blocked")
        else:
            event("VERIFIED", "All eight protected contract cases passed")
            incident["policy_decision"] = evaluate_repair(
                broken_source, (candidate / "app.py").read_text(encoding="utf-8"),
                incident["repair"]["sha256"], OLD, NEW).to_dict()
            if not incident["policy_decision"]["allowed"]:
                raise RuntimeError(incident["policy_decision"]["reason"])
            event("POLICY_ALLOWED", "Approved exact fixture change for local staging; candidate digest checked")
            assert_enabled()
            active.stop()
            active = Service(candidate / "app.py", folder / "replay.jsonl", "replay")
            code, actual = request(active.port, "/checkout", REPLAY)
            incident["replay"] = {"input": REPLAY, "baseline_status": failure_status,
                                  "status": code, "response": actual, "candidate_sha256": incident["repair"]["sha256"]}
            if code != 200 or actual != {"total_cents": 250, "currency": "INR"}:
                raise RuntimeError("Legacy checkout replay failed")
            incident["replay"]["passed"] = True
            event("REPLAY_PASSED", "Replayed the failing checkout on the candidate")
            active.stop()
            try:
                active = Service(candidate / "app.py", folder / "recovery.jsonl", "patched-staging",
                                 response_delay_ms=650 if latency_fault else 0)
                reference_service = Service(folder / "healthy" / "app.py", folder / "reference.jsonl", "canary-reference")
                event("CANARY_STARTED", "Authorized local candidate receives 20% of synthetic traffic; reference receives 80%")
                observations = canary(active.port, reference_service.port, 4 if insufficient_traffic else 30)
                (folder / "canary-samples.json").write_text(json.dumps(observations, indent=2), encoding="utf-8")
                incident["canary"] = {key: value for key, value in observations.items() if key != "raw_samples"}
                incident["recovery"] = observations["candidate"]
                incident["recovery_metrics"] = request(active.port, "/metrics")[1]
                incident["postdeploy_fault_injected"] = postdeploy_fault
                incident["latency_fault_injected"] = latency_fault
                incident["recovery_proof"] = recovery_gate(incident["after_tests"], incident["recovery"], baseline=observations["reference"])
                reference_gate = recovery_gate(incident["after_tests"], observations["reference"], minimum_requests=30)
                incident["reference_proof"] = reference_gate
                if reference_gate["decision"] != "PASS" and incident["recovery_proof"]["decision"] == "PASS":
                    incident["recovery_proof"].update(decision="INCONCLUSIVE", passed=False,
                        action="Reference did not pass; do not promote, investigate environment")
                decision = incident["recovery_proof"]["decision"]
                event("RECOVERY_DECISION", f"{decision}: {incident['recovery_proof']['action']}")
                if postdeploy_fault or decision == "FAIL":
                    raise RuntimeError("Injected post-deployment gate failure" if postdeploy_fault else "Recovery gate failed")
                if decision == "INCONCLUSIVE":
                    incident["status"] = "INCONCLUSIVE"
                    event("INCONCLUSIVE", "Not enough reliable evidence to promote; local trial ends and human review is required")
                else:
                    incident["status"] = "RESOLVED"
                    event("RESOLVED", "Tests, correctness, error, latency and traffic gates passed in the local observation window")
            except Exception as exc:
                if active:
                    active.stop()
                event("ROLLBACK", str(exc))
                active = Service(folder / "healthy" / "app.py", folder / "rollback.jsonl", "rollback-known-good")
                incident["rollback"] = measure(active.port)
                incident["status"] = rollback_status(incident["rollback"])
                event(incident["status"], "Recorded recovery after restoring known-good fixture")
    except Exception as exc:
        incident["status"] = "ESCALATED"
        incident["error"] = f"{type(exc).__name__}: {exc}" if not ai else type(exc).__name__ + ": live diagnosis or workflow failed; inspect configuration locally"
        event("ESCALATED", incident["error"])
    finally:
        if reference_service:
            reference_service.stop()
        if active:
            active.stop()
        incident["elapsed_seconds"] = round(time.monotonic() - started, 3)
        incident["finished_at"] = now()
        incident["service_stopped_after_demo"] = True
        event("FINISHED", "Demo processes stopped; evidence and report retained")
        (folder / "incident.json").write_text(json.dumps(incident, indent=2), encoding="utf-8")
        render(incident, folder / "report.html")
        seal(folder)
        db.close()
    return incident, folder
