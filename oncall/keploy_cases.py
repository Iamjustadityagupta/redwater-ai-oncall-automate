"""Prepare a private, scenario-specific Keploy suite for the bound candidate.

Use the v1beta1 Http schema of the checked-in Keploy recordings. Generate
expectations on a fresh reference process rather than the patch under test.
"""
from datetime import datetime, timezone
import json
from pathlib import Path

from oncall import replay_gate, safe_runner


def fixtures(folder, name, reference, http):
    policy = json.loads(safe_runner.trusted(name, "scenario.json"))
    tests = Path(folder) / "keploy/test-set-0/tests"
    tests.mkdir(parents=True)
    suite = []
    for i, case in enumerate(replay_gate.cases(policy), 1):
        payload = case["payload"]
        status, body = http(reference, "/process", payload)
        if (status != case["expected_status"] or not isinstance(body, dict)
                or replay_gate.canonical(body.get(case["expected_field"])) != replay_gate.canonical(case["expected_value"])):
            raise ValueError("Reference failed the independent replay expectation")
        now = datetime.now(timezone.utc)
        stamp = now.isoformat().replace("+00:00", "Z")
        label = f"post-process-{i:03d}"
        request = {"method": "POST", "proto_major": 1, "proto_minor": 1,
                   "url": "http://127.0.0.1:8080/process", "body": json.dumps(payload),
                   "header": {"Content-Type": "application/json", "Host": "127.0.0.1:8080"},
                   "timestamp": stamp}
        response = {"status_code": status, "header": {"Content-Type": "application/json"},
                    "body": json.dumps(body), "status_message": "OK", "timestamp": stamp}
        spec = {"metadata": {}, "req": request, "resp": response, "objects": [], "created": int(now.timestamp()),
                "app_port": 8080, "assertions": {"noise": {"header.Date": [], "header.Server": []}}}
        doc = {"version": "api.keploy.io/v1beta1", "kind": "Http", "name": label, "spec": spec}
        # JSON is a YAML flow document. No YAML tags or arbitrary serialized objects.
        (tests / f"{label}.yaml").write_bytes(replay_gate.canonical(doc) + b"\n")
        suite.append({"payload": payload, "status": status, "body": body})
    return suite


def summarize(log, name, revision, expected):
    policy = json.loads(safe_runner.trusted(name, "scenario.json"))
    data = Path(log).read_bytes()
    if len(data) > 2_000_000:
        raise ValueError("Unusually large candidate request log")
    rows = [json.loads(line) for line in data.splitlines()]
    if (len(rows) != expected or expected != len(replay_gate.cases(policy))
            or any(row.get("status") != 200 or row.get("revision") != revision
                   or row.get("service") != policy["service"] for row in rows)
            or len({r["request_id"] for r in rows}) != expected):
        raise ValueError("Keploy traffic missing or inconsistent")
    return {"http_requests": len(rows), "revision": revision, "log_sha256": safe_runner.sha(data)}
