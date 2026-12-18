"""Unified single-incident orchestrator: fault injection, diagnosis, repair, verification, replay, canary, rollback, proof, PR, and benchmark."""
import argparse
import ast
import difflib
import hashlib
import json
import math
import shlex
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
from tempfile import TemporaryDirectory
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

from oncall import backend_v68 as b68, github_review, hackdays as hd, fixture_runtime, docker_contract
from oncall import diagnosis_grade, keploy_cases, replay_gate, safe_runner
from oncall.repair_rules import synthesize
from oncall.policy import recovery_gate
from oncall.proof import AuditTrail, seal, verify_proof
from oncall.report import render
from oncall.runner import ROOT, child_env, doctor
from packages.domain_loader import domain

CATALOG_DIR = ROOT / "demo" / "fault-injection" / "catalog"
gateway = domain("domains.04-agentic-intelligence.model-gateway.omega_ai")
candidate_slot = domain("domains.08-deployment-and-recovery.traffic-management.engine").candidate_slot
rollback_status = domain("domains.08-deployment-and-recovery.rollback-controller.engine").rollback_status
recalculate = domain("domains.09-verification.evidence-integrity.recompute").recalculate


assert_enabled = domain("domains.06-trust-and-security.emergency-kill-switch.engine").assert_enabled


def check_local_candidate(candidate, broken, simulated=False):
    assert_enabled()
    safe_runner.check(candidate, broken, simulated)


def observation_record(windows, budget):
    """Expose numerical symptoms without leaking the seeded cause to the model."""
    lines = []
    for index, row in enumerate(windows, 1):
        lines.append(f"Window {index}: {row['requests']} probes, {row['server_errors']} server errors, "
                     f"{row['failed_assertions']} incorrect responses, p95 {row['p95_latency_ms']} ms "
                     f"(budget {budget} ms).")
    text = "\n".join(lines)
    return {"id": "OBS", "path": "observations.txt", "text": text, "sha256": _sha(text.encode())}


def _now():
    return datetime.now(timezone.utc).isoformat()


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def list_scenarios():
    """Return all seeded fault-injection scenarios sorted by ID."""
    if not CATALOG_DIR.is_dir():
        return []
    items = []
    for folder in sorted(CATALOG_DIR.iterdir()):
        meta = folder / "scenario.json"
        if folder.is_dir() and meta.is_file():
            data = json.loads(meta.read_text(encoding="utf-8"))
            data["path"] = str(folder)
            items.append(data)
    return items


def load_scenario(scenario_id):
    """Load one seeded scenario and validate its required artifacts."""
    if scenario_id not in safe_runner.PINS or scenario_id == "legacy":
        raise ValueError(f"Unknown scenario: {scenario_id}")
    folder = (CATALOG_DIR / scenario_id).resolve()
    if not folder.is_relative_to(CATALOG_DIR.resolve()) or not (folder / "scenario.json").is_file():
        raise ValueError(f"Unknown scenario: {scenario_id}")
    data = json.loads(safe_runner.trusted(scenario_id, "scenario.json"))
    for req in ("broken/app.py", "healthy/app.py", "contract.py"):
        if not (folder / req).is_file():
            raise ValueError(f"Scenario {scenario_id} missing {req}")
    data["folder"] = folder
    return data


def _http_json(port, path, payload=None, timeout=5.0):
    raw = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=raw,
        headers={"Content-Type": "application/json"},
    )
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as exc:
        resp = exc
    with resp:
        text = resp.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(text)
        except json.JSONDecodeError:
            body = text
        return resp.status, body


class LocalHttpService:
    """Managed local HTTP process for one scenario revision."""

    def __init__(self, app_path, log_path, revision, response_delay_ms=0, *, port=None, expected=None):
        if port is None:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
        self.port = port
        self.process = subprocess.Popen(
            [
                *safe_runner.command(app_path, expected=expected),
                "--port", str(self.port),
                "--log", str(log_path),
                "--revision", revision,
                "--response-delay-ms", str(response_delay_ms),
            ],
            env=child_env(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline:
                if self.process.poll() is not None:
                    raise RuntimeError("Target service exited during startup")
                try:
                    code, body = _http_json(self.port, "/health", timeout=1.5)
                    if code == 200 and isinstance(body, dict) and body.get("revision") == revision:
                        return
                except (OSError, urllib.error.URLError):
                    pass
                time.sleep(0.05)
            raise RuntimeError("Target service did not become ready")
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


def _probe_case(port, case, capture=None):
    started = time.perf_counter()
    try:
        if capture is not None:
            row = replay_gate.sample(_http_json, port, case)
            capture.append(row)
            code, body = row["status"], row["body"]
        else:
            code, body = _http_json(port, "/process", case["payload"])
    except (OSError, urllib.error.URLError):
        code, body = 599, {}
    expected_status = case.get("expected_status", 200)
    field = case.get("expected_field")
    ok = code == expected_status and isinstance(body, dict)
    if ok and field is not None:
        ok = field in body and replay_gate.canonical(body[field]) == replay_gate.canonical(case["expected_value"])
    return {
        "status": code,
        "correct_total": ok,
        "latency_ms": round((time.perf_counter() - started) * 1000, 3),
    }


def _summarize(results, elapsed):
    latencies = sorted(r["latency_ms"] for r in results)
    count = len(results)
    errors = sum(1 for r in results if r["status"] >= 500)
    failures = sum(1 for r in results if not r["correct_total"])
    return {
        "requests": count,
        "server_errors": errors,
        "failed_assertions": failures,
        "correct_responses": sum(1 for r in results if r["correct_total"]),
        "error_rate": errors / count if count else None,
        "observation_seconds": round(elapsed, 3),
        "p95_latency_ms": latencies[math.ceil(0.95 * count) - 1] if count else None,
        "latency_samples": count,
        "throughput_rps": round(count / elapsed, 2) if elapsed > 0 else 0,
    }


def _measure(port, cases, count=10, delay=0.01, capture=None):
    results = []
    started = time.monotonic()
    for idx in range(count):
        results.append(_probe_case(port, cases[idx % len(cases)], capture))
        if delay:
            time.sleep(delay)
    return _summarize(results, time.monotonic() - started)


def _canary(candidate_port, reference_port, cases, candidate_requests=30):
    candidate, reference = [], []
    started = time.monotonic()
    # Keep sampling until both the request count and recovery policy's
    # one-second observation window are satisfied. Finish complete 1:4
    # routing cycles so the recorded traffic ratio remains exact.
    idx = 0
    while len(candidate) < candidate_requests or time.monotonic() - started < 1.0:
        for _ in range(5):
            if candidate_slot(idx):
                candidate.append(_probe_case(candidate_port, cases[len(candidate) % len(cases)]))
            else:
                reference.append(_probe_case(reference_port, cases[len(reference) % len(cases)]))
            idx += 1
            time.sleep(0.005)
    elapsed = time.monotonic() - started
    return {
        "candidate": _summarize(candidate, elapsed),
        "reference": _summarize(reference, elapsed),
        "candidate_share": 0.2,
        "routing": "Local sequential synthetic canary (20% candidate / 80% reference)",
        "raw_samples": {"candidate": candidate, "reference": reference},
    }


def _run_contract(contract_path, source_dir, *, sandbox="auto"):
    """Verify baseline fails (exit 1) and candidate passes (exit 0) via Docker or local subprocess."""
    use_docker = False
    if sandbox == "docker":
        use_docker = True
    elif sandbox == "auto":
        info = doctor()
        use_docker = bool(info.get("docker_ready") and info.get("image_ready"))

    if use_docker:
        return None  # Caller invokes b68.verify / hackdays.semantic directly.

    def _exec(target_dir):
        proc = subprocess.run(
            safe_runner.command(Path(target_dir) / "app.py", contract=contract_path),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            env=child_env(),
        )
        lines = proc.stdout.splitlines()
        marker = "AEGIS_CONTRACT_FAIL" if proc.returncode == 1 else "AEGIS_CONTRACT_PASS" if proc.returncode == 0 else None
        return {"exit_code": proc.returncode, "contract_marker": bool(marker and marker in lines)}

    return _exec(source_dir)


def _verify_proposal(proposal_dir, contract_path, approval_sha256, *, sandbox="auto"):
    remote = sandbox in ("docker", "auto") and docker_contract.configured()
    use_docker = sandbox == "docker" and not remote
    if sandbox == "auto" and not remote:
        info = doctor()
        use_docker = bool(info.get("docker_ready") and info.get("image_ready"))

    if use_docker:
        res = b68.verify(proposal_dir, contract_path, approval_sha256)
        res["runner"] = "restricted_docker_container"
        (Path(proposal_dir) / "verification.json").write_bytes(b68.dump(res).encode())
        return res

    folder = Path(proposal_dir).resolve()
    m = b68.read_json(folder / "proposal.json")
    name = b68.repair_path(m.get("path"))
    _, old, test = b68.clean_tree(folder / "baseline", contract_path)
    _, new, test2 = b68.clean_tree(folder / "candidate", contract_path)
    if test != test2 or _sha(test) != m.get("contract_sha256"):
        raise ValueError("Contract changed")
    a, b = dict(old), dict(new)
    if set(a) != set(b) or [n for n in a if a[n] != b[n]] != [name]:
        raise ValueError("Only selected file may change")
    orig = a[name].decode().replace("\r\n", "\n")
    cand = b[name].decode().replace("\r\n", "\n")
    ast.parse(cand)
    diff = b68.change_diff(name, orig, cand).encode()
    if not diff or _sha(diff) != m.get("diff_sha256") or diff != (folder / "patch.diff").read_bytes():
        raise ValueError("Diff changed")
    if approval_sha256 != m.get("approval_sha256"):
        raise ValueError("Approval mismatch")

    actual = hd.semantic(folder / "baseline", folder / "candidate", contract_path)
    if any(actual[key] != m.get(key) for key in ("approval_sha256", "candidate_sha256", "baseline_sha256")):
        raise ValueError("Proposal contents changed since approval")

    if remote:
        # Only digests of built-in fixtures can execute on the verification service.
        result = docker_contract.verify(actual["approval_sha256"])
        (folder / "verification.json").write_bytes(b68.dump(result).encode())
        return result

    # Even a self-consistent replacement manifest cannot authorize native host code.
    safe_runner.check(b[name], orig, m.get("ai", {}).get("provider") == "simulated-bad-patch")
    b_res = _run_contract(contract_path, folder / "baseline", sandbox="local")
    if b_res != {"exit_code": 1, "contract_marker": True}:
        result = {"status": "BLOCKED_BASELINE_NOT_REPRODUCED", "baseline": b_res, "runner": safe_runner.RUNNER, "automatic_authority": False}
    else:
        c_res = _run_contract(contract_path, folder / "candidate", sandbox="local")
        result = {
            "status": "CONTRACT_PASSED_REVIEW_ONLY" if c_res == {"exit_code": 0, "contract_marker": True} else "CONTRACT_FAILED",
            "baseline": b_res,
            "candidate": c_res,
            "approval_sha256": approval_sha256,
            "runner": safe_runner.RUNNER,
            "automatic_authority": False,
            "note": "Pinned harness and bounded AST interpretation. Native candidate Python requires Docker.",
        }
    (folder / "verification.json").write_bytes(b68.dump(result).encode())
    return result


def validate_model_scope(original, candidate):
    """Limit fixture edits before contract execution. This is not OS isolation."""
    def split(source):
        module = ast.parse(source)
        functions = [node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == "process"]
        if len(functions) != 1:
            raise ValueError("Expected one process function")
        function = functions[0]
        body = ast.Module(body=function.body, type_ignores=[])
        function.body = []
        return ast.dump(module), body

    before, _ = split(original)
    after, body = split(candidate)
    if before != after:
        raise ValueError("Only the process function body may change")
    allowed = {"ValueError", "MemoryError", "int", "str", "float", "bool", "dict", "list",
               "isinstance", "type", "len", "sum", "min", "max", "range", "round", "sorted"}
    methods = {"get", "append", "pop", "items", "keys", "values", "clear", "extend", "copy"}
    for node in ast.walk(body):
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal, ast.FunctionDef,
                             ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda, ast.With, ast.AsyncWith)):
            raise ValueError("Unsupported statement in local model patch")
        if isinstance(node, ast.Attribute) and node.attr not in methods:
            if ast.unparse(node) not in {"os.getenv", "time.sleep"} or not isinstance(node.ctx, ast.Load):
                raise ValueError("Unsupported attribute in local model patch")
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute):
                if node.func.attr == "getenv" and (not node.args or not isinstance(node.args[0], ast.Constant)
                                                   or node.args[0].value != "AEGIS_TAX_BPS"):
                    raise ValueError("Unexpected configuration field")
            elif not isinstance(node.func, ast.Name) or node.func.id not in allowed:
                raise ValueError("Unsupported call in local model patch")


def _prepare_proposal(scenario, proposal_dir, *, provider="offline", consent_external=False, simulate_bad_patch=False, ai_send=None):
    """Build a generic-python-v1 proposal directory using live AI or controlled offline mode."""
    sc_dir = scenario["folder"]
    contract_path = sc_dir / "contract.py"
    target = scenario.get("target_file", "app.py")

    # Auto is deterministic first. An explicitly selected provider remains strict/model-first.
    if provider == "auto" and not simulate_bad_patch:
        text = (sc_dir / "broken" / target).read_text("utf8")
        try:
            synthesize(text)
        except ValueError:
            pass
        else:
            provider = "offline"

    if not simulate_bad_patch and provider in ("local", "ollama", "docker-model", "gemini", "gemini-alt"):
        return b68.prepare(
            sc_dir / "broken",
            target,
            contract_path,
            scenario["issue"] + " Edit only the body of process(payload). Keep all other code unchanged.",
            proposal_dir,
            mode=provider,
            send=ai_send,
            allow_external=consent_external,
        )

    attempts = []
    if not simulate_bad_patch and provider == "auto":
        try:
            return b68.prepare(
                sc_dir / "broken",
                target,
                contract_path,
                scenario["issue"],
                proposal_dir,
                mode="auto",
                send=ai_send,
                allow_external=consent_external,
            )
        except gateway.AIError:
            # Preserve a safe account of provider failure without recording source or credentials.
            attempts.append({"provider": "auto", "status": "FALLBACK",
                             "reason": "No validated model patch. Trying a source rewrite."})

    # The proposal uses only source syntax. No reference tree enters this function.
    _, entries, test_bytes = b68.clean_tree(sc_dir / "broken", contract_path)
    broken_text = dict(entries)[target].decode("utf8").replace("\r\n", "\n")
    derivation = None
    if simulate_bad_patch:
        # Inject a no-op comment change so the diff is non-empty yet keeps the bug intact.
        candidate_text = broken_text + "\n# simulated ineffective patch\n"
    else:
        candidate_text, derivation = synthesize(broken_text)
    revised = [(n, candidate_text.encode() if n == target else raw) for n, raw in entries]
    out = Path(proposal_dir).resolve()
    out.mkdir(parents=True, exist_ok=False)
    b68.stage(out / "baseline", entries)
    b68.stage(out / "candidate", revised)
    diff_bytes = b68.change_diff(target, broken_text, candidate_text).encode()
    (out / "patch.diff").write_bytes(diff_bytes)
    plan = hd.semantic(out / "baseline", out / "candidate", contract_path)
    manifest = {
        **plan,
        "adapter": "generic-python-v1",
        "path": target,
        "contract_sha256": _sha(test_bytes),
        "diff_sha256": _sha(diff_bytes),
        "ai": {"provider": "source-rewrite" if not simulate_bad_patch else "simulated-bad-patch", "mode": provider},
        "derivation": derivation,
        "attempts": attempts,
        "automatic_authority": False,
    }
    (out / "proposal.json").write_bytes(b68.dump(manifest).encode())
    return manifest


def break_target(scenario_id, output=ROOT / "runs"):
    """Trigger one seeded fault in isolation and emit a structured webhook-ready alert payload."""
    scenario = load_scenario(scenario_id)
    sc_dir = scenario["folder"]
    run_id = uuid.uuid4().hex[:12]
    folder = Path(output).resolve() / f"fault-{scenario_id}-{run_id}"
    folder.mkdir(parents=True, exist_ok=True)
    svc = LocalHttpService(sc_dir / "broken" / "app.py", folder / "failure.jsonl", f"broken-{scenario_id}")
    try:
        captured = []
        warmup = max(0, int(scenario.get("fault_burst_count", 0)) - 20)
        if warmup:
            _measure(svc.port, scenario["fault_requests"], count=warmup, delay=0.0, capture=captured)
        windows = [
            _measure(svc.port, scenario["fault_requests"], count=10, delay=0.005, capture=captured),
            _measure(svc.port, scenario["fault_requests"], count=10, delay=0.005, capture=captured),
        ]
        _, metrics = _http_json(svc.port, "/metrics")
    finally:
        svc.stop()

    budget = float(scenario.get("latency_budget_ms", 200.0))
    err_breach = all((w.get("error_rate") or 0) >= 0.2 or w.get("failed_assertions", 0) > 0 for w in windows)
    lat_breach = all((w.get("p95_latency_ms") or 0) > budget for w in windows)
    alert = {
        "event": "aegis.alert.firing",
        "alert_id": run_id,
        "scenario_id": scenario_id,
        "service": scenario["service"],
        "severity": scenario.get("severity", "P1"),
        "fired_at": _now(),
        "breach": {"error_or_assertion": err_breach, "latency_slo": lat_breach, "latency_budget_ms": budget},
        "windows": windows,
        "metrics_preview": metrics,
        "log_file": str(folder / "failure.jsonl"),
    }
    (folder / "alert.json").write_text(json.dumps(alert, indent=2), encoding="utf-8")
    return alert


def _replay_candidate(command, candidate, expected):
    # Only the generated command is eligible to authorize publication.
    if command != "candidate":
        raise ValueError("Only a supervised candidate may be replayed")
    app = candidate.resolve()
    if candidate.is_symlink() or _sha(app.read_bytes()) != expected:
        raise ValueError("Candidate changed before replay")
    name, _, interpreted = safe_runner.identify(app.read_bytes())
    if not interpreted or name == "legacy":
        raise ValueError("Keploy requires an approved catalog candidate")
    folder = app.parent.parent
    log = folder / "keploy-service.jsonl"
    if log.exists() or log.is_symlink():
        raise ValueError("Keploy requires a new log")
    revision = "keploy-" + expected[:16]
    args = [*safe_runner.command(app, expected=expected), "--port", "8080",
            "--log", str(log), "--revision", revision]
    cmd = subprocess.list2cmdline(args) if sys.platform == "win32" else shlex.join(args)
    with TemporaryDirectory(prefix="aegis-keploy-") as workspace:
        ref = LocalHttpService(CATALOG_DIR / name / "healthy/app.py", folder / "keploy-reference.jsonl", "oracle")
        try:
            suite = keploy_cases.fixtures(workspace, name, ref.port, _http_json)
        finally:
            ref.stop()
        result = hd.keploy_replay(cmd, consent=True, workspace=workspace)
    if _sha(app.read_bytes()) != expected:
        raise ValueError("Candidate changed during replay")
    if result.get("status") != "CLI_EXIT_ZERO" or result.get("exit_code") != 0:
        return {"status": "CLI_FAILED", "exit_code": result.get("exit_code")}
    traffic = keploy_cases.summarize(log, name, revision, len(suite))
    (folder / "keploy-cases.json").write_bytes(replay_gate.canonical(suite))
    return {**traffic, "status": "CLI_EXIT_ZERO", "exit_code": result["exit_code"],
            "suite_sha256": replay_gate.digest(suite), "candidate_sha256": expected, "scope": "generated-candidate"}



_keploy_publication_allowed = replay_gate.keploy_valid


def run_incident(
    scenario_id,
    output=ROOT / "runs",
    *,
    provider="offline",
    consent_external=False,
    sandbox="auto",
    simulate_bad_patch=False,
    simulate_rollback=False,
    repo=None,
    approve_pr=False,
    allow_external=False,
    notify_n8n=False,
    keploy_command=None,
    on_event=None,
    ai_send=None,
    pr_request=None,
    knowledge_send=None,
    notify_send=None,
    monitor_context=None,
    monitor_recover=None,
    allow_fixture_fallback=True,
    allow_gemini_switch=False,
    hosted=False,
):
    """Execute one seeded incident end-to-end under a single incident ID."""
    from packages.local_config import load_local_env

    load_local_env()
    assert_enabled()
    if sandbox not in ("auto", "local", "docker", "docker-ci"):
        raise ValueError("Invalid verification sandbox")
    if simulate_bad_patch and simulate_rollback:
        raise ValueError("Choose only one fault drill")
    if provider not in gateway.MODES:
        raise ValueError(f"Unknown AI mode: {provider}")
    if provider in gateway.CLOUD and consent_external is not True:
        raise ValueError("External AI consent required for cloud providers")

    scenario = load_scenario(scenario_id)
    sc_dir = scenario["folder"]
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    incident_id = uuid.uuid4().hex[:12]
    folder = output / incident_id
    folder.mkdir(parents=True, exist_ok=False)
    audit = AuditTrail(folder / "audit.jsonl")

    incident = {
        "id": incident_id,
        "scenario_id": scenario_id,
        "scenario_title": scenario["title"],
        "category": scenario["category"],
        "service": scenario["service"],
        "status": "RUNNING",
        "started_at": _now(),
        "postdeploy_fault_injected": simulate_rollback,
        "provider": provider,
        "timeline": [],
        "sponsor_receipts": {"github": {"status": "BLOCKED_RECOVERY_REQUIRED" if repo else "SKIPPED_NO_REPO"}},
        "keploy_required": bool(keploy_command),
    }

    if monitor_context is not None:
        if provider != "offline" or not callable(monitor_recover):
            raise ValueError("Monitored demo requires trusted offline recovery callback")
        incident["monitoring"] = {k: v for k, v in monitor_context.items() if k != "records"}
        incident["monitoring"]["scope"] = "owned synthetic target; fixture replay is separate from target recovery"

    db = sqlite3.connect(output / "incidents.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS incidents (id TEXT PRIMARY KEY, status TEXT NOT NULL, document TEXT NOT NULL)")

    def event(stage, detail):
        incident["timeline"].append({"time": _now(), "stage": stage, "detail": detail})
        audit.append(incident["timeline"][-1])
        db.execute("INSERT OR REPLACE INTO incidents VALUES (?, ?, ?)", (incident_id, incident["status"], json.dumps(incident)))
        db.commit()
        if on_event:
            on_event(json.loads(json.dumps(incident)))

    # A hosted worker without local LLM servers uses live evidence retrieval.
    local_diagnosis = (hosted and provider in ("local", "auto") and allow_fixture_fallback
                       and not simulate_bad_patch
                       and not any(gateway.readiness().get(k) for k in fixture_runtime.ENGINES))
    # Pin a successful alternate for the remaining steps. Never bounce between models.
    route = provider
    switch_allowed = bool(allow_gemini_switch and provider in gateway.CLOUD
                          and consent_external and not simulate_bad_patch)
    incident["recovery_plan"] = {
        "alternate_gemini": switch_allowed,
        "known_repair": bool((provider == "auto" or allow_fixture_fallback)
                             and not simulate_bad_patch and provider != "offline"),
        "sandbox": sandbox,
    }
    outage = None

    def generate(step, operation):
        nonlocal route, outage
        if outage and not simulate_bad_patch:
            raise gateway.AIError(outage)
        while True:
            try:
                return operation(route)
            except gateway.AIError as exc:
                message = gateway.scrub(str(exc))[:360]
                # A refused connection or timed-out model cannot produce the second
                # response either. Keep the original cause and avoid a second wait.
                # Validation errors can still be followed by a valid patch response.
                if route in gateway.SINGLE_MODES and any(reason in message for reason in (
                        "connection refused", "timed out", "transport or JSON response failed",
                        "HTTP 404", "HTTP 500")):
                    outage = message
                    raise
                if route in gateway.CLOUD and any(code in message for code in ("HTTP 401","HTTP 403","HTTP 429")):
                    outage = message
                    raise
                if route not in gateway.CLOUD or not any(code in message for code in
                        ("HTTP 502", "HTTP 503", "HTTP 504", "Transient failure cooldown active")):
                    raise
                outage = message
                if not switch_allowed or route != provider or (folder / "proposal").exists():
                    raise
                other = "gemini-alt" if provider == "gemini" else "gemini"
                try:
                    different = gateway.config(other).model != gateway.config(route).model
                except gateway.AIError:
                    different = False
                if not different:
                    raise
                incident["provider_switch"] = {"from":route,"to":other,"step":step,"reason":message}
                event("PROVIDER_SWITCH", f"{step}: {route} unavailable. Trying {other}.")
                route, outage = other, None

    active = None
    ref_svc = None
    started = time.monotonic()

    try:
        healthy_src = safe_runner.trusted(scenario_id, "healthy/app.py").decode()
        broken_src = safe_runner.trusted(scenario_id, "broken/app.py").decode()
        for sub, text in (("healthy", healthy_src), ("broken", broken_src)):
            (folder / sub).mkdir(exist_ok=True)
            (folder / sub / "app.py").write_bytes(text.encode())

        # 1. Baseline
        active = LocalHttpService(folder / "healthy" / "app.py", folder / "baseline.jsonl", "known-good")
        incident["baseline"] = _measure(active.port, scenario["baseline_requests"], count=10, delay=0.005)
        if incident["baseline"]["correct_responses"] != 10:
            raise RuntimeError("Baseline health check failed")
        if monitor_context is not None:
            event("MONITOR_ALERT", f"Observed target breach: {monitor_context['alert_id']}")
        event("BASELINE", f"10 baseline requests passed on {scenario['service']}")
        active.stop()

        # 2. Fault injection & detection
        active = LocalHttpService(folder / "broken" / "app.py", folder / "failure.jsonl", "bad-deploy")
        event("FAULT_INJECTED", f"Injected {scenario['category']} fault: {scenario['title']}")
        captured = []
        warmup = max(0, int(scenario.get("fault_burst_count", 0)) - 20)
        if warmup:
            _measure(active.port, scenario["fault_requests"], count=warmup, delay=0.0, capture=captured)
        w1 = _measure(active.port, scenario["fault_requests"], count=10, delay=0.005, capture=captured)
        w2 = _measure(active.port, scenario["fault_requests"], count=10, delay=0.005, capture=captured)
        incident["alert_windows"] = [w1, w2]
        incident["latency_budget_ms"] = float(scenario.get("latency_budget_ms", 200.0))
        budget = float(scenario.get("latency_budget_ms", 200.0))
        fault_detected = any(
            (w.get("error_rate") or 0) >= 0.2 or w.get("failed_assertions", 0) > 0 or (w.get("p95_latency_ms") or 0) > budget
            for w in (w1, w2)
        )
        if not fault_detected:
            raise RuntimeError("Injected fault did not trip detection gate")
        incident["failure_metrics"] = _http_json(active.port, "/metrics")[1]
        event("DETECTED", f"Alert fired on {scenario['service']} (errors={w2['server_errors']}/10, p95={w2['p95_latency_ms']}ms)")

        diff_txt = "".join(difflib.unified_diff(
            healthy_src.splitlines(True), broken_src.splitlines(True),
            fromfile="known-good/app.py", tofile="bad-deploy/app.py",
        ))
        (folder / "recent-change.diff").write_text(diff_txt, encoding="utf-8")
        (folder / "recent-change.txt").write_text(diff_txt, encoding="utf-8")

        # 3. Evidence + AI diagnosis + optional Olostep
        # Keep answer-bearing diffs and fixture comments out of diagnosis prompts.
        function = next(n for n in ast.parse(broken_src).body if isinstance(n, ast.FunctionDef) and n.name == "process")
        code = ast.unparse(function)
        failed = [row for row in captured if row["status"] >= 400 or row["latency_ms"] > budget]
        summary = "\n".join(json.dumps(row, sort_keys=True) for row in (failed[:2] + captured[:1]))
        evidence = {"records": [
            observation_record([w1, w2], budget),
            {"id": "TRACE", "path": "failure-sample.jsonl", "text": summary, "sha256": _sha(summary.encode())},
            {"id": "SRC", "path": "process.py", "text": code, "sha256": _sha(code.encode())},
        ]}
        observations = evidence["records"][0]
        (folder / "observations.txt").write_bytes(observations["text"].encode())
        if monitor_context is not None:
            evidence["records"].extend(monitor_context["records"])
        (folder / "evidence.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        incident["evidence"] = [{k: v for k, v in rec.items() if k != "text"} for rec in evidence["records"]]

        if local_diagnosis:
            diag = fixture_runtime.diagnose(evidence)
        elif provider != "offline":
            try:
                diag = generate("diagnosis", lambda mode: gateway.analyze(evidence, mode, consent=consent_external))
            except Exception as exc:
                diag = {
                    "suspected_cause": "No diagnosis returned.",
                    "evidence_ids": [],
                    "next_check": "Reproduce the failing request",
                    "proposed_fix": "Await independent verification",
                    "ai_error": type(exc).__name__,
                    "ai_reason": gateway.scrub(str(exc))[:360] if isinstance(exc, gateway.AIError) else type(exc).__name__,
                    "mode": "unavailable",
                }
        else:
            diag = diagnosis_grade.infer(captured, budget)
        grade = diagnosis_grade.grade(diag, incident["evidence"], scenario_id)
        diag["grade"] = grade
        diag["diagnosed_correctly"] = grade["correct"] if grade["cited"] else None
        diag["observations"] = observations["text"].splitlines()
        incident["diagnosis"] = diag

        if allow_external and scenario.get("olostep_query"):
            try:
                olostep_res = hd.knowledge(scenario["olostep_query"], consent=True, send=knowledge_send)
            except Exception as exc:
                olostep_res = {"provider": "Olostep", "status": "UNAVAILABLE", "reason": str(exc)}
        else:
            olostep_res = {"provider": "Olostep", "status": "SKIPPED_CONSENT_OR_OFFLINE"}
        incident["sponsor_receipts"]["olostep"] = olostep_res
        if diag.get("ai_error"):
            event("DIAGNOSIS_FALLBACK", "Provider unavailable. No diagnosis credit.")
        else:
            event("DIAGNOSED", f"Suspected cause: {diag['suspected_cause'][:120]}")

        # 4. Patch proposal (generic-python-v1)
        proposal_dir = folder / "proposal"
        try:
            manifest = generate("patch", lambda mode: _prepare_proposal(
                {**scenario, "issue": "Fix the observed regression. " + observations["text"] + "\n" + summary[:470]},
                proposal_dir, provider="offline" if local_diagnosis else mode, consent_external=consent_external,
                simulate_bad_patch=simulate_bad_patch, ai_send=ai_send,
            ))
        except gateway.AIError as exc:
            # Fallback can derive a new repair only before staging.
            if (not incident["recovery_plan"]["known_repair"] or proposal_dir.exists()
                    or monitor_context is not None):
                raise
            incident["fallback_reason"] = gateway.scrub(str(exc))[:360]
            manifest = _prepare_proposal(scenario, proposal_dir, provider="offline")
        if local_diagnosis:
            incident["fallback_reason"] = "Local retrieval completed. Deriving the repair from the failing code."
        if provider != "offline" and manifest["ai"].get("provider") == "source-rewrite":
            incident.setdefault("fallback_reason", "Deterministic source repair selected. No model patch credit.")
            event("PATCH_FALLBACK", "Deriving a bounded source rewrite. No AI patch credit.")
        patch_diff = (proposal_dir / "patch.diff").read_text(encoding="utf-8")
        (folder / "repair.diff").write_text(patch_diff, encoding="utf-8")
        cand_dir = folder / "candidate"
        cand_dir.mkdir(exist_ok=True)
        cand_bytes = (proposal_dir / "candidate" / "app.py").read_bytes()
        (cand_dir / "app.py").write_bytes(cand_bytes)
        (folder / "verification-contract.py").write_bytes((sc_dir / "contract.py").read_bytes())
        incident["verification_contract_sha256"] = manifest["contract_sha256"]
        incident["repair"] = {
            "kind": manifest["adapter"],
            "derivation": manifest.get("derivation"),
            "approval_sha256": manifest["approval_sha256"],
            "candidate_sha256": _sha(cand_bytes),
            "diff": patch_diff,
            "model_generated": manifest["ai"].get("provider") not in ("source-rewrite", "simulated-bad-patch"),
            "patch_provider": manifest["ai"].get("provider"),
        }
        event("PATCH_PROPOSED", f"Generated candidate patch (digest {manifest['approval_sha256'][:12]})")

        if incident["repair"]["model_generated"]:
            validate_model_scope((sc_dir / "broken" / "app.py").read_bytes(), cand_bytes)

        check_local_candidate(cand_bytes, broken_src, simulate_bad_patch)
        # 5. Independent contract + Keploy verify gate
        if sandbox == "docker-ci":
            receipt = fixture_runtime.receipt("docker", scenario_id, manifest["approval_sha256"])
            if not receipt:
                raise ValueError("No matching Docker result. Choose local verification for this candidate.")
            incident["docker_receipt"] = receipt
            event("DOCKER_RECEIPT", f"Matched Docker CI run {receipt['run']}. Rechecking on this worker.")
        if sandbox in ("docker", "auto") and docker_contract.configured():
            event("DOCKER_VERIFYING", "Running the baseline and repair in the Docker verification service.")
        verification = _verify_proposal(proposal_dir, sc_dir / "contract.py", manifest["approval_sha256"],
                                        sandbox="local" if sandbox == "docker-ci" else sandbox)
        incident["after_tests"] = {
            "passed": verification.get("status") == "CONTRACT_PASSED_REVIEW_ONLY",
            "status": verification.get("status"),
            "runner": verification.get("runner"),
            "baseline": verification.get("baseline"),
            "candidate": verification.get("candidate"),
        }
        if verification.get("runner") == docker_contract.RUNNER:
            incident["after_tests"]["execution_id"] = verification["execution_id"]
            event("DOCKER_CHECKED", "Docker verification job " + verification["execution_id"])

        if not incident["after_tests"]["passed"]:
            keploy_res = {"status": "SKIPPED_CONTRACT_FAILED"}
        elif keploy_command:
            try:
                keploy_res = _replay_candidate(keploy_command, cand_dir / "app.py", _sha(cand_bytes))
            except Exception as exc:
                keploy_res = {"status": "CLI_FAILED", "reason": str(exc)}
        else:
            keploy_res = {"status": "SKIPPED_NOT_CONFIGURED" if not shutil.which("keploy") else "SKIPPED_NO_APP_COMMAND"}
        if not isinstance(keploy_res, dict):
            keploy_res = {"status": "CLI_FAILED", "reason": "Invalid replay receipt"}
        keploy_res = {**keploy_res, "proposal_sha256": manifest["approval_sha256"]}
        incident["sponsor_receipts"]["keploy"] = keploy_res

        if not incident["after_tests"]["passed"]:
            incident["status"] = "ESCALATED"
            event("ESCALATED", f"Candidate blocked by contract verification ({verification.get('status')})")
        else:
            event("VERIFIED", f"Contract passed ({verification.get('runner')}); baseline failed, candidate passed")

            # 6. Replay the exact failure window on a fresh candidate process.
            active.stop()
            active = LocalHttpService(cand_dir / "app.py", folder / "replay.jsonl", "replay-candidate",
                                      expected=incident["repair"]["candidate_sha256"])
            response = replay_gate.execute(_http_json, active.port, captured)
            incident["replay"] = replay_gate.record(folder, incident, captured, response)
            replay_gate.validate(folder, incident)
            event("REPLAY_PASSED", f"Replayed {len(captured)} HTTP requests on the approved candidate")
            if keploy_command and not _keploy_publication_allowed(incident, manifest["approval_sha256"]):
                incident["sponsor_receipts"]["github"] = {"status": "BLOCKED_KEPLOY_REQUIRED"}
                raise ValueError("Requested Keploy replay failed or did not bind to the candidate")
            assert_enabled()
            # 7. Canary + recovery gate + auto-rollback
            check_local_candidate((cand_dir / "app.py").read_bytes(), broken_src, simulate_bad_patch)
            active.stop()
            try:
                active = LocalHttpService(
                    cand_dir / "app.py",
                    folder / "recovery.jsonl",
                    "patched-staging",
                    response_delay_ms=650 if simulate_rollback else 0, expected=incident["repair"]["candidate_sha256"],
                )
                ref_svc = LocalHttpService(folder / "healthy" / "app.py", folder / "reference.jsonl", "canary-reference")
                event("CANARY_STARTED", "Canary routing 20% candidate / 80% reference")
                obs = _canary(active.port, ref_svc.port, scenario["fault_requests"], candidate_requests=30)
                (folder / "canary-samples.json").write_text(json.dumps(obs, indent=2), encoding="utf-8")
                incident["canary"] = {k: v for k, v in obs.items() if k != "raw_samples"}
                incident["recovery"] = obs["candidate"]
                incident["recovery_metrics"] = _http_json(active.port, "/metrics")[1]

                proof_gate = recovery_gate(
                    incident["after_tests"],
                    incident["recovery"],
                    baseline=obs["reference"],
                    latency_limit_ms=budget,
                )
                ref_gate = recovery_gate(incident["after_tests"], obs["reference"], minimum_requests=30, latency_limit_ms=budget)
                if ref_gate["decision"] != "PASS" and proof_gate["decision"] == "PASS":
                    proof_gate.update(decision="INCONCLUSIVE", passed=False, action="Reference failed; investigate environment")
                incident["recovery_proof"] = proof_gate
                incident["reference_proof"] = ref_gate
                event("RECOVERY_DECISION", f"{proof_gate['decision']}: {proof_gate['action']}")

                if simulate_rollback or proof_gate["decision"] == "FAIL":
                    raise RuntimeError("Injected post-deploy regression" if simulate_rollback else "Recovery gate failed")
                if proof_gate["decision"] == "INCONCLUSIVE":
                    incident["status"] = "INCONCLUSIVE"
                    event("INCONCLUSIVE", "Insufficient canary confidence; human review required")
                else:
                    replay_gate.validate(folder, incident)
                    assert_enabled()
                    incident["status"] = "RESOLVED"
                    event("RESOLVED", f"Verified recovery on {scenario['service']} in {round(time.monotonic() - started, 2)}s")
            except Exception as exc:
                if active:
                    active.stop()
                event("ROLLBACK", str(exc))
                active = LocalHttpService(folder / "healthy" / "app.py", folder / "rollback.jsonl", "rollback-known-good")
                rollback_start = time.monotonic()
                rows = [_probe_case(active.port, scenario["fault_requests"][i % len(scenario["fault_requests"])])
                        for i in range(10)]
                incident["rollback"] = _summarize(rows, time.monotonic() - rollback_start)
                (folder / "rollback-samples.json").write_text(json.dumps(rows), encoding="utf-8")
                incident["status"] = rollback_status(incident["rollback"])
                if incident["rollback"]["p95_latency_ms"] > budget:
                    incident["status"] = "ESCALATED"
                event(incident["status"], "Known-good service restored" if incident["status"] == "ROLLED_BACK"
                      else "Rollback checks failed. Operator intervention required")
    except Exception as exc:
        incident["status"] = "ESCALATED"
        incident["error"] = f"{type(exc).__name__}: {exc}"
        event("ESCALATED", incident["error"])
    finally:
        if ref_svc:
            ref_svc.stop()
        if active:
            active.stop()
        if monitor_context is not None:
            incident["monitoring"]["replay_status"] = incident["status"]
            if incident["status"] == "RESOLVED":
                try:
                    recovery = monitor_recover()
                    incident["monitoring"]["target_recovery"] = recovery
                    if not recovery["passed"]:
                        incident["status"] = "INCONCLUSIVE"
                    event("MONITORED_RECOVERY", "Known-good target restoration: " + ("verified" if recovery["passed"] else "not verified"))
                except Exception as exc:
                    incident["status"] = "INCONCLUSIVE"
                    incident["monitoring"]["target_recovery"] = {"passed": False, "error": type(exc).__name__}
                    event("MONITORED_RECOVERY", "Target restoration failed")
            else:
                incident["monitoring"]["target_recovery"] = {"passed": False, "reason": "Replay did not resolve"}
        if incident["status"] in ("RESOLVED", "ROLLED_BACK"):
            try:
                (folder / "incident.json").write_text(json.dumps(incident, indent=2), encoding="utf-8")
                seal(folder)
                decision = recalculate(folder)
                if not decision["valid"]:
                    raise ValueError(decision.get("reason", "Unverified recovery"))
            except (ValueError, OSError) as exc:
                incident["status"] = "ESCALATED"
                incident["error"] = f"Evidence validation failed: {exc}"
                event("ESCALATED", incident["error"])
        if incident["status"] == "RESOLVED":
            try:
                # Plan only after a positive canary. Publication always needs a later approval.
                if repo:
                    target_path = f"demo/fault-injection/catalog/{scenario_id}/broken/app.py"
                    pr_plan, _, _ = github_review.plan_generic(proposal_dir, repo, target_path, scenario_id=scenario_id)
                    if approve_pr and allow_external and not _keploy_publication_allowed(incident, manifest["approval_sha256"]):
                        pr_receipt = {**pr_plan, "status": "BLOCKED_KEPLOY_REQUIRED",
                                      "reason": "Successful Keploy replay required before publication"}
                    elif approve_pr and allow_external:
                        # A pre-run flag cannot approve a digest that does not yet exist.
                        pr_receipt = {**pr_plan, "reason": "Review the plan and approve its SHA-256 after recovery"}
                    else:
                        pr_receipt = pr_plan
                    incident["sponsor_receipts"]["github"] = pr_receipt
                    event("PR_STAGE", f"GitHub status: {pr_receipt['status']}")
                else:
                    incident["sponsor_receipts"]["github"] = {"status": "SKIPPED_NO_REPO"}
            except (ValueError, OSError, KeyError) as exc:
                incident["sponsor_receipts"]["github"] = {"status": "PLAN_BLOCKED", "reason": str(exc)}
                event("PR_BLOCKED", "Could not prepare a review plan")
        incident["elapsed_seconds"] = round(time.monotonic() - started, 3)
        incident["finished_at"] = _now()
        event("FINISHED", "Replay services stopped; sealing recovery proof")
        from integrations.slack.adapter import message as slack_message

        incident["sponsor_receipts"]["slack_preview"] = slack_message(incident)
        if notify_n8n and allow_external:
            # The webhook adapter reads the terminal record from disk.
            (folder / "incident.json").write_text(json.dumps(incident, indent=2), encoding="utf-8")
            try:
                incident["sponsor_receipts"]["n8n"] = hd.notification(
                    incident_id,
                    consent=True,
                    send=notify_send,
                    runs_dir=output,
                    include_summary=True,
                )
            except Exception as exc:
                incident["sponsor_receipts"]["n8n"] = {"status": "FAILED", "reason": str(exc)}
        else:
            incident["sponsor_receipts"]["n8n"] = {"status": "SKIPPED_CONSENT_OR_OFFLINE"}
        (folder / "incident.json").write_text(json.dumps(incident, indent=2), encoding="utf-8")
        render(incident, folder / "report.html")
        seal(folder)
        incident["proof_integrity"] = verify_proof(folder)
        incident["proof_recomputed"] = recalculate(folder)
        (folder / "incident.json").write_text(json.dumps(incident, indent=2), encoding="utf-8")
        seal(folder)
        incident["proof_integrity"] = verify_proof(folder)
        db.execute("INSERT OR REPLACE INTO incidents VALUES (?, ?, ?)", (incident_id, incident["status"], json.dumps(incident)))
        db.commit()
        db.close()

    return incident, folder


def _load_run_folder(incident_id, runs_dir=ROOT / "runs"):
    import re as _re
    if not isinstance(incident_id, str) or not _re.fullmatch(r"[a-f0-9]{12}", incident_id):
        raise ValueError("Invalid incident ID")
    base = Path(runs_dir).resolve()
    folder = (base / incident_id).resolve()
    if not folder.is_relative_to(base) or not (folder / "incident.json").is_file():
        raise ValueError("Incident not found")
    if not verify_proof(folder, require_signed=True)["valid"]:
        raise ValueError("Incident proof integrity failed")
    incident = json.loads((folder / "incident.json").read_text(encoding="utf-8"))
    if incident.get("id") != incident_id:
        raise ValueError("Incident ID mismatch")
    return folder, incident


def _persist_run_update(folder, incident):
    (folder / "incident.json").write_text(json.dumps(incident, indent=2), encoding="utf-8")
    seal(folder)
    incident["proof_integrity"] = verify_proof(folder)
    (folder / "incident.json").write_text(json.dumps(incident, indent=2), encoding="utf-8")
    seal(folder)
    incident["proof_integrity"] = verify_proof(folder)
    db_path = folder.parent / "incidents.sqlite"
    if db_path.is_file():
        db = sqlite3.connect(db_path)
        try:
            db.execute("CREATE TABLE IF NOT EXISTS incidents (id TEXT PRIMARY KEY, status TEXT NOT NULL, document TEXT NOT NULL)")
            db.execute("INSERT OR REPLACE INTO incidents VALUES (?, ?, ?)", (incident["id"], incident["status"], json.dumps(incident)))
            db.commit()
        finally:
            db.close()
    return incident


def plan_incident_pr(incident_id, repo, *, runs_dir=ROOT / "runs", target_path=None):
    """Build an exact-digest GitHub Draft PR plan for a completed incident run."""
    folder, incident = _load_run_folder(incident_id, runs_dir)
    proposal_dir = folder / "proposal"
    if not (proposal_dir / "proposal.json").is_file():
        raise ValueError("Incident does not contain a generic-python-v1 proposal")
    scenario_id = incident.get("scenario_id") or "incident"
    resolved_target = target_path or f"demo/fault-injection/catalog/{scenario_id}/broken/app.py"
    pr_plan, _, _ = github_review.plan_generic(proposal_dir, repo, resolved_target, scenario_id=scenario_id)
    incident.setdefault("sponsor_receipts", {})["github"] = pr_plan
    _persist_run_update(folder, incident)
    return pr_plan, incident


def publish_incident_pr(incident_id, repo, approved_sha256, *, allow_external=False, runs_dir=ROOT / "runs", target_path=None, sandbox="auto", request=None):
    """Publish a verified Draft PR after exact-digest approval and fresh contract recheck."""
    if allow_external is not True:
        raise ValueError("Explicit external publication consent required")
    folder, incident = _load_run_folder(incident_id, runs_dir)
    proposal_dir = folder / "proposal"
    contract_path = folder / "verification-contract.py"
    if not (proposal_dir / "proposal.json").is_file() or not contract_path.is_file():
        raise ValueError("Incident proposal or verification contract missing")
    scenario_id = incident.get("scenario_id") or "incident"
    resolved_target = target_path or f"demo/fault-injection/catalog/{scenario_id}/broken/app.py"
    m = b68.read_json(proposal_dir / "proposal.json")
    if not _keploy_publication_allowed(incident, m.get("approval_sha256")):
        raise ValueError("Publication blocked: successful Keploy replay required for this proposal")
    assert_enabled()
    proof = recalculate(folder)
    if incident.get("status") != "RESOLVED" or not proof.get("valid") or proof.get("decision") != "PASS":
        raise ValueError("Publication requires verified recovery")
    if _sha((proposal_dir / "candidate" / "app.py").read_bytes()) != incident["repair"]["candidate_sha256"]:
        raise ValueError("Candidate differs from replayed patch")
    trusted = load_scenario(scenario_id)["folder"]
    check_local_candidate((proposal_dir / "candidate" / "app.py").read_bytes(),
                          (trusted / "broken" / "app.py").read_text(encoding="utf-8"), False)
    if (contract_path.read_bytes() != (trusted / "contract.py").read_bytes()
            or (proposal_dir / "baseline" / "app.py").read_bytes() != (trusted / "broken" / "app.py").read_bytes()):
        raise ValueError("Stored contract or baseline differs from trusted scenario")
    pr_receipt = github_review.publish_generic(
        proposal_dir,
        repo,
        resolved_target,
        approved_sha256,
        allow_external=True,
        scenario_id=scenario_id,
        request=request or github_review.api,
        verify_fn=lambda d: _verify_proposal(d, contract_path, m["approval_sha256"], sandbox=sandbox),
    )
    incident.setdefault("sponsor_receipts", {})["github"] = pr_receipt
    from integrations.slack.adapter import message as slack_message
    incident["sponsor_receipts"]["slack_preview"] = slack_message(incident)
    _persist_run_update(folder, incident)
    return pr_receipt, incident


def notify_incident(incident_id, *, allow_external=False, force=False, runs_dir=ROOT / "runs", send=None):
    """Dispatch a terminal incident summary to the configured n8n/Slack webhook."""
    if allow_external is not True:
        raise ValueError("Explicit external notification consent required")
    folder, incident = _load_run_folder(incident_id, runs_dir)
    receipt = hd.notification(
        incident_id,
        consent=True,
        send=send,
        runs_dir=folder.parent,
        include_summary=True,
        force=force,
    )
    incident.setdefault("sponsor_receipts", {})["n8n"] = receipt
    _persist_run_update(folder, incident)
    return receipt, incident


def run_benchmark(output=ROOT / "runs", *, provider="offline", consent_external=False, sandbox="auto", progress=None, hosted=False):
    """Measure controlled scenarios with a separate offline rollback drill."""
    output = Path(output).resolve()
    scenarios = list_scenarios()
    records = []

    for sc in scenarios:
        if progress:
            progress(len(records), len(scenarios)+1, sc["id"])
        inc, folder = run_incident(sc["id"], output=output, provider=provider, consent_external=consent_external, sandbox=sandbox, hosted=hosted)
        patch = (inc.get("repair") or {}).get("patch_provider")
        verified = (inc["status"] == "RESOLVED"
                    and inc.get("replay", {}).get("passed") is True
                    and inc.get("proof_integrity", {}).get("valid") is True
                    and inc.get("proof_recomputed", {}).get("valid") is True
                    and inc.get("proof_recomputed", {}).get("decision") == "PASS"
                    and inc.get("recovery_proof", {}).get("passed") is True
                    and inc.get("after_tests", {}).get("passed") is True)
        records.append({
            "patch_provider": patch,
            "verified": verified,
            "diagnosis_source": inc.get("diagnosis", {}).get("mode") or provider,
            "grade": inc.get("diagnosis", {}).get("grade", {}),
            "replayed": inc.get("replay", {}).get("passed") is True,
            "scenario_id": sc["id"],
            "category": sc["category"],
            "service": sc["service"],
            "incident_id": inc["id"],
            "status": inc["status"],
            "diagnosed_correctly": inc.get("diagnosis", {}).get("diagnosed_correctly"),
            "contract_passed": bool(inc.get("after_tests", {}).get("passed")),
            "proof_valid": inc.get("proof_integrity", {}).get("valid") is True and inc.get("proof_recomputed", {}).get("valid") is True,
            "elapsed_seconds": inc["elapsed_seconds"],
            "folder": str(folder),
        })

    if progress:
        progress(len(records), len(scenarios)+1, "rollback drill")
    # Keep rollback independent of model availability.
    rb_inc, rb_folder = run_incident(
        "null-pointer-deploy",
        output=output,
        provider="offline",
        consent_external=False,
        sandbox=sandbox,
        simulate_rollback=True,
    )
    rollback_drill = {
        "provider": "offline",
        "scenario_id": "null-pointer-deploy (postdeploy-rollback-drill)",
        "incident_id": rb_inc["id"],
        "status": rb_inc["status"],
        "rolled_back_cleanly": (rb_inc["status"] == "ROLLED_BACK"
                               and rb_inc.get("proof_integrity", {}).get("valid") is True
                               and rb_inc.get("proof_recomputed", {}).get("valid") is True),
        "elapsed_seconds": rb_inc["elapsed_seconds"],
        "folder": str(rb_folder),
    }

    total = len(records)
    fixed = sum(1 for r in records if r["contract_passed"])
    recovered = [r for r in records if r["verified"]]
    resolved = len(recovered)
    mean_sec = round(sum(r["elapsed_seconds"] for r in recovered) / resolved, 3) if resolved else None

    correct = sum(r["grade"].get("correct") is True for r in records)
    graded = sum(bool(r["grade"]) for r in records)
    summary = {
        "generated_at": _now(),
        "provider": provider,
        "sandbox": sandbox,
        "total_incidents": total,
        "diagnosed_correctly": correct,
        "graded_incidents": graded,
        "replays_passed": sum(r["replayed"] for r in records),
        "ollama_verified": sum(r["patch_provider"] == "ollama" for r in recovered),
        "diagnosis_accuracy_pct": round(100 * correct / total, 1) if total and graded else None,
        "fixed_with_passing_tests": fixed,
        "fix_pass_rate_pct": round(100.0 * fixed / total, 1) if total else 0.0,
        "resolved_end_to_end": resolved,
        "mean_resolution_seconds": mean_sec,
        "rollback_safety_drill": rollback_drill,
        "runs": records,
        "note": "Timings cover verified local runs only. Diagnosis matches use a fixed rubric on six known cases.",
    }
    output.mkdir(parents=True, exist_ok=True)
    tmp = output / f".benchmark-{uuid.uuid4().hex}.tmp"
    try:
        tmp.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        tmp.replace(output / "benchmark-latest.json")
    finally:
        tmp.unlink(missing_ok=True)
    return summary


def benchmark_passed(summary):
    rows = summary["runs"]
    return (len(rows) == summary["total_incidents"] == 6
            and len({row["scenario_id"] for row in rows}) == 6
            and all(row["status"] == "RESOLVED" and row["proof_valid"]
                    and row["contract_passed"] and row.get("verified") is True and row.get("replayed") is True
                    and (row.get("grade", {}).get("correct") is True if summary.get("provider","offline") == "offline"
                         else row.get("patch_provider") == summary["provider"] if summary["provider"] == "ollama"
                         else bool(row.get("patch_provider"))) for row in rows)
            and summary["rollback_safety_drill"]["rolled_back_cleanly"] is True)


def main():
    if sys.argv[1:2] == ["adapt"]:
        from oncall.adaptive import main as adaptive_main
        return adaptive_main(sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("adapt", help="Rule-first expression repair with local Ollama fallback")
    sub.add_parser("list", help="List seeded fault-injection scenarios")
    brk = sub.add_parser("break", help="Trigger a seeded fault and emit alert payload")
    brk.add_argument("scenario")
    brk.add_argument("--output", default=str(ROOT / "runs"))

    run_p = sub.add_parser("run", help="Run one incident end-to-end")
    run_p.add_argument("scenario")
    run_p.add_argument("--output", default=str(ROOT / "runs"))
    run_p.add_argument("--provider", choices=gateway.MODES, default="offline")
    run_p.add_argument("--sandbox", choices=["auto", "docker", "local"], default="auto")
    run_p.add_argument("--simulate-bad-patch", action="store_true")
    run_p.add_argument("--simulate-rollback", action="store_true")
    run_p.add_argument("--strict-provider", action="store_true",
                       help="Stop if the selected model cannot generate a patch (auto has its own fallback)")
    run_p.add_argument("--repo")
    run_p.add_argument("--approve-pr", action="store_true", help="Compatibility flag. Publication requires separate review of the resulting SHA-256.")
    run_p.add_argument("--allow-external", action="store_true")
    run_p.add_argument("--notify-n8n", action="store_true")
    run_p.add_argument("--keploy-command", choices=("candidate",), help="Replay the supervised candidate on port 8080 with Keploy.")

    bm = sub.add_parser("benchmark", help="Run all 6 scenarios + rollback drill")
    bm.add_argument("--output", default=str(ROOT / "runs"))
    bm.add_argument("--provider", choices=gateway.MODES, default="offline")
    bm.add_argument("--sandbox", choices=["auto", "docker", "local"], default="auto")
    bm.add_argument("--allow-external", action="store_true")

    args = parser.parse_args()
    if args.action == "list":
        print(json.dumps(list_scenarios(), indent=2))
        return 0
    if args.action == "break":
        print(json.dumps(break_target(args.scenario, args.output), indent=2))
        return 0
    if args.action == "run":
        inc, folder = run_incident(
            args.scenario,
            output=args.output,
            provider=args.provider,
            consent_external=args.allow_external,
            sandbox=args.sandbox,
            allow_fixture_fallback=not args.strict_provider,
            simulate_bad_patch=args.simulate_bad_patch,
            simulate_rollback=args.simulate_rollback,
            repo=args.repo,
            approve_pr=args.approve_pr,
            allow_external=args.allow_external,
            notify_n8n=args.notify_n8n,
            keploy_command=args.keploy_command,
        )
        print(json.dumps({"incident_id": inc["id"], "status": inc["status"], "elapsed_seconds": inc["elapsed_seconds"], "folder": str(folder)}, indent=2))
        return 0 if inc["status"] == "RESOLVED" else 2
    res = run_benchmark(args.output, provider=args.provider, consent_external=args.allow_external, sandbox=args.sandbox)
    print(json.dumps(res, indent=2))
    return 0 if benchmark_passed(res) else 2


if __name__ == "__main__":
    sys.exit(main())
