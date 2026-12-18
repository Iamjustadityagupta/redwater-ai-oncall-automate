"""Record and reissue the original synthetic HTTP request sequence.

Check coverage, ordering, value types, latency and the exact source identity.
The sampled service is deliberately separate from the later canary.
"""
import hashlib
import json
import math
from pathlib import Path
import time

from oncall import safe_runner

TRACE = "replay-samples.json"
ENGINE = "http-capture-v1"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def cases(policy):
    requests = policy["fault_requests"]
    warmup = max(0, int(policy.get("fault_burst_count", 0)) - 20)
    if not requests or warmup > 500:
        raise ValueError("Invalid replay workload")
    return [requests[i % len(requests)] for count in (warmup, 10, 10) for i in range(count)]


def sample(http, port, case):
    start = time.perf_counter()
    status, body = http(port, "/process", case["payload"])
    elapsed = round((time.perf_counter() - start) * 1000, 3)
    if not isinstance(body, dict):
        raise ValueError("Expected a JSON object from the service")
    return {"payload": case["payload"], "status": status, "body": body, "latency_ms": elapsed}


def execute(http, port, captured):
    # Send the captured payloads, including the entire cache warmup, in order.
    return [sample(http, port, row) for row in captured]


def _stats(rows, workload):
    if not isinstance(rows, list) or not rows or len(rows) != len(workload):
        raise ValueError("Replay missing, empty or incomplete")
    failures, latencies = 0, []
    for row, case in zip(rows, workload):
        if canonical(row["payload"]) != canonical(case["payload"]):
            raise ValueError("Replay request differs from the captured workload")
        status, body, latency = row["status"], row["body"], row["latency_ms"]
        if (type(status) is not int or not 100 <= status <= 599 or not isinstance(body, dict)
                or type(latency) not in (int, float) or not math.isfinite(latency) or latency < 0):
            raise ValueError("Invalid replay sample")
        field = case["expected_field"]
        correct = (status == case["expected_status"] and field in body
                   and canonical(body[field]) == canonical(case["expected_value"]))
        if field == "cached" and (type(body.get("cache_size")) is not int or not 1 <= body["cache_size"] <= 64):
            correct = False
        failures += int(not correct)
        latencies.append(latency)
    return {"failed": failures, "p95_ms": sorted(latencies)[math.ceil(len(rows)*.95)-1]}


def assess(trace, incident):
    policy = json.loads(safe_runner.trusted(incident["scenario_id"], "scenario.json"))
    workload = cases(policy)
    before = _stats(trace["before"], workload)
    after = _stats(trace["after"], workload)
    threshold = policy["latency_budget_ms"]
    if not before["failed"] and before["p95_ms"] <= threshold:
        raise ValueError("Replay lacks evidence of the original regression")
    passed = not after["failed"] and after["p95_ms"] <= threshold
    return {"engine": ENGINE, "passed": passed, "requests": len(workload), "before": before,
            "after": after, "trace_sha256": digest(trace), "incident_id": incident["id"],
            "candidate_sha256": incident["repair"]["candidate_sha256"],
            "proposal_sha256": incident["repair"]["approval_sha256"]}


def record(folder, incident, before, after):
    data = {"before": before, "after": after}
    receipt = assess(data, incident)
    (Path(folder) / TRACE).write_bytes(canonical(data) + b"\n")
    return receipt


def validate(folder, incident):
    trace = json.loads((Path(folder) / TRACE).read_bytes())
    expected = assess(trace, incident)
    if not expected["passed"] or canonical(expected) != canonical(incident["replay"]):
        raise ValueError("HTTP replay missing, failed or inconsistent")
    for path in ("candidate/app.py", "proposal/candidate/app.py"):
        if safe_runner.sha((Path(folder) / path).read_bytes()) != expected["candidate_sha256"]:
            raise ValueError("Replayed candidate changed")
    return expected


def keploy_valid(incident, proposal_digest):
    receipts = incident.get("sponsor_receipts")
    receipt = receipts.get("keploy") if isinstance(receipts, dict) else None
    tests = incident.get("after_tests")
    return (isinstance(tests, dict) and tests.get("passed") is True
            and isinstance(receipt, dict) and receipt.get("status") == "CLI_EXIT_ZERO"
            and type(receipt.get("exit_code")) is int and receipt["exit_code"] == 0
            and isinstance(proposal_digest, str) and bool(proposal_digest)
            and receipt.get("proposal_sha256") == proposal_digest
            and receipt.get("scope") == "generated-candidate"
            and type(receipt.get("http_requests")) is int and receipt["http_requests"] > 0
            and isinstance(receipt.get("log_sha256"), str) and len(receipt["log_sha256"]) == 64
            and isinstance(receipt.get("suite_sha256"), str) and len(receipt["suite_sha256"]) == 64
            and isinstance(incident.get("repair"), dict)
            and isinstance(receipt.get("candidate_sha256"), str)
            and len(receipt["candidate_sha256"]) == 64
            and receipt["candidate_sha256"] == incident["repair"].get("candidate_sha256"))


def verify_pipeline(folder, incident, files):
    """Re-derive every binding needed for a recovery verdict, including after a reseal."""
    from oncall import diagnosis_grade, hackdays
    from oncall.backend_v68 import change_diff
    from oncall.repair_rules import synthesize

    stages = [event["stage"] for event in incident["timeline"]]
    sequence = ["VERIFIED", "REPLAY_PASSED", "CANARY_STARTED", "RECOVERY_DECISION"]
    if incident["status"] == "RESOLVED":
        sequence.append("RESOLVED")
        if any(stage in stages for stage in ("ROLLBACK", "ROLLED_BACK", "ESCALATED", "INCONCLUSIVE")):
            raise ValueError("Recovery conflicts with audit trail")
    if "PR_STAGE" in stages:
        sequence.append("PR_STAGE")
    if [s for s in stages if s in sequence] != sequence:
        raise ValueError("Missing or out-of-order verification events")

    if "scenario_id" not in incident:
        evidence = incident["replay"]
        expected = {"input": {"items": [{"unit_price_cents": 250}]}, "baseline_status": 500, "status": 200,
                    "response": {"total_cents": 250, "currency": "INR"}, "passed": True,
                    "candidate_sha256": files["candidate/app.py"]}
        if (canonical(expected) != canonical(evidence) or incident["repair"]["sha256"] != expected["candidate_sha256"]
                or "proposal/proposal.json" in files or "latency_budget_ms" in incident):
            raise ValueError("Invalid checkout replay")
        return
    required = {TRACE, "proposal/proposal.json", "proposal/verification.json", "proposal/patch.diff",
                "proposal/baseline/app.py", "proposal/candidate/app.py", "candidate/app.py",
                "verification-contract.py", "observations.txt", "repair.diff"}
    if not required.issubset(files) or "latency_budget_ms" not in incident:
        raise ValueError("Missing sealed verification evidence")
    trace = validate(folder, incident)
    name = incident["scenario_id"]
    proposal = folder / "proposal"
    original = safe_runner.trusted(name, "broken/app.py")
    if (files["proposal/baseline/app.py"] != safe_runner.sha(original)
            or files["verification-contract.py"] != safe_runner.sha(safe_runner.trusted(name, "contract.py"))):
        raise ValueError("Untrusted baseline or contract")
    patched = (folder / "candidate/app.py").read_bytes()
    safe_runner.check(patched, original.decode())
    expected_diff = change_diff("app.py", original.decode(), patched.decode())
    manifest = json.loads((proposal / "proposal.json").read_bytes())
    actual = hackdays.semantic(proposal / "baseline", proposal / "candidate", folder / "verification-contract.py")
    if (any(actual[k] != manifest[k] for k in ("approval_sha256", "candidate_sha256", "baseline_sha256"))
            or actual["approval_sha256"] != trace["proposal_sha256"] or manifest["path"] != "app.py"
            or manifest["contract_sha256"] != files["verification-contract.py"]
            or manifest["diff_sha256"] != files["proposal/patch.diff"]
            or manifest["diff_sha256"] != safe_runner.sha(expected_diff.encode())
            or incident["repair"]["diff"] != expected_diff):
        raise ValueError("Proposal differs from the replayed repair")
    if incident["repair"]["patch_provider"] == "source-rewrite":
        candidate, rule = synthesize(original.decode())
        if patched != candidate.encode() or manifest["derivation"] != rule or incident["repair"]["derivation"] != rule:
            raise ValueError("Source derivation mismatch")
    diag = incident["diagnosis"]
    if diag.get("mode") == "request-analysis":
        raw = json.loads((folder / TRACE).read_bytes())
        prediction = diagnosis_grade.infer(raw["before"], incident["latency_budget_ms"])
        if any(diag.get(k) != value for k, value in prediction.items()):
            raise ValueError("Offline diagnosis differs from the observations")
    score = diagnosis_grade.grade(diag, incident["evidence"], name, replay=True,
                                    legacy=diag["grade"].get("method") == "cause-rubric-v1")
    if (canonical(score) != canonical(diag["grade"])
            or diag.get("diagnosed_correctly") is not (score["correct"] if score["cited"] else None)):
        raise ValueError("Recomputed diagnosis grade differs")
    receipt = json.loads((proposal / "verification.json").read_bytes())
    if (receipt.get("runner") != incident["after_tests"]["runner"]
            or incident["after_tests"]["passed"] is not True
            or receipt["status"] != "CONTRACT_PASSED_REVIEW_ONLY"
            or receipt["approval_sha256"] != actual["approval_sha256"]
            or canonical(receipt["baseline"]) != canonical({"exit_code": 1, "contract_marker": True})
            or canonical(receipt["candidate"]) != canonical({"exit_code": 0, "contract_marker": True})):
        raise ValueError("Missing failing-before and passing-after contract markers")
    # A CI-backed run also requires independent fail-before and pass-after live checks.
    ci_requested = incident.get("recovery_plan", {}).get("sandbox") == "docker-ci"
    if ci_requested or "docker_receipt" in incident or "DOCKER_RECEIPT" in stages:
        from oncall import fixture_runtime
        expected = fixture_runtime.receipt("docker", name, actual["approval_sha256"])
        sequence = ("PATCH_PROPOSED", "DOCKER_RECEIPT", "VERIFIED", "REPLAY_PASSED")
        if (not ci_requested or expected is None or canonical(incident.get("docker_receipt")) != canonical(expected)
                or receipt["runner"] != safe_runner.RUNNER
                or tuple(event for event in stages if event in sequence) != sequence):
            raise ValueError("Missing, stale or inconsistent Docker CI verification")
    if incident["keploy_required"] is not False or keploy_valid(incident, actual["approval_sha256"]):
        from oncall.keploy_cases import summarize
        if (not keploy_valid(incident, actual["approval_sha256"])
                or not {"keploy-service.jsonl", "keploy-cases.json"}.issubset(files)):
            raise ValueError("Explicit Keploy replay was unsuccessful")
        recorded = incident["sponsor_receipts"]["keploy"]
        suite = json.loads((folder / "keploy-cases.json").read_bytes())
        trace_rows = json.loads((folder / TRACE).read_bytes())["after"]
        expected_cases = [{k: row[k] for k in ("payload", "status", "body")} for row in trace_rows]
        if canonical(suite) != canonical(expected_cases) or digest(suite) != recorded["suite_sha256"]:
            raise ValueError("Keploy case mismatch")
        receipt = summarize(folder / "keploy-service.jsonl", name,
                            "keploy-" + trace["candidate_sha256"][:16], len(suite))
        if any(receipt[k] != recorded.get(k) for k in receipt):
            raise ValueError("Keploy execution log mismatch")
