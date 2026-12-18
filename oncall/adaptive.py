"""Run adaptive, expression-only repairs against independently supplied case splits."""
import argparse
from contextlib import contextmanager
import difflib
from hashlib import sha256
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import math
from pathlib import Path
import threading
import time
import uuid

from oncall import signing
from oncall.adaptive_patch import source_expression, propose, replace
from oncall.candidate_checks import strict_json
from oncall.expressions import evaluate, parse, scalar
from oncall.local_model import generate
from oncall.signing import canonical
from packages.domain_loader import domain

enabled = domain("domains.06-trust-and-security.emergency-kill-switch.engine").assert_enabled
BUDGET_MS = 250
ORDER = ["FAULT_REPRODUCED", "PROPOSED", "VERIFIED", "REPLAY_PASSED", "CANARY_STARTED",
         "RECOVERY_DECISION", "RESOLVED"]


def validate(spec):
    if type(spec) is not dict or set(spec) != {"issue", "contract", "replay", "canary"}:
        raise ValueError("Expected issue and three case splits")
    if type(spec["issue"]) is not str or not 1 <= len(spec["issue"]) <= 500:
        raise ValueError("Invalid problem description")
    seen = set()
    for key in ("contract", "replay", "canary"):
        rows = spec[key]
        if type(rows) is not list or not 3 <= len(rows) <= 100:
            raise ValueError("Each split needs 3 to 100 examples")
        for row in rows:
            if type(row) is not dict or set(row) != {"payload", "expected"}:
                raise ValueError("Malformed case")
            scalar(row["expected"])
            evaluate(parse("0"), row["payload"])
            payload = canonical(row["payload"])
            if payload in seen:
                raise ValueError("Duplicate or leaked case")
            seen.add(payload)


def observe(node, payload):
    try:
        return {"status": 200, "value": evaluate(node, payload)}
    except (TypeError, KeyError, ValueError, ArithmeticError) as exc:
        return {"status": 422, "error": type(exc).__name__}


@contextmanager
def service(node):
    """Serve an already validated expression. A new server is used for each stage."""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            size = int(self.headers.get("Content-Length", "-1"))
            if self.path != "/process" or not 0 < size <= 65536:
                self.send_error(400)
                return
            result = observe(node, strict_json(self.rfile.read(size)))
            raw = canonical(result)
            self.send_response(result["status"])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    class Server(HTTPServer):
        def get_request(self):
            sock, addr = super().get_request()
            sock.settimeout(2)
            return sock, addr

    with Server(("127.0.0.1", 0), Handler) as http:
        thread = threading.Thread(target=http.serve_forever, args=(.02,), daemon=True)
        thread.start()
        try:
            yield http.server_port
        finally:
            http.shutdown()
            thread.join(3)


def probes(expr, cases):
    with service(parse(expr)) as port:
        rows = []
        for case in cases:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            start = time.perf_counter()
            try:
                conn.request("POST", "/process", canonical(case["payload"]))
                res = conn.getresponse()
                result = strict_json(res.read(4096))
                if res.status != result["status"]:
                    raise ValueError("Mismatched HTTP response")
                rows.append({"payload": case["payload"], "result": result,
                             "ms": round((time.perf_counter()-start)*1000, 3)})
            finally:
                conn.close()
    return rows


def metrics(rows, cases, expr):
    if len(rows) != len(cases) or not rows:
        raise ValueError("Missing responses")
    latencies, wrong = [], 0
    node = parse(expr)
    for row, case in zip(rows, cases):
        if (canonical(row["payload"]) != canonical(case["payload"])
                or canonical(row["result"]) != canonical(observe(node, case["payload"]))):
            raise ValueError("Request or response is inconsistent")
        ms = row["ms"]
        if type(ms) not in (float, int) or not math.isfinite(ms) or ms < 0:
            raise ValueError("Invalid latency")
        latencies.append(ms)
        wrong += canonical(row["result"]) != canonical({"status": 200, "value": case["expected"]})
    p95 = sorted(latencies)[math.ceil(.95*len(rows))-1]
    return {"requests": len(rows), "failed": wrong, "p95_ms": p95, "passed": wrong == 0 and p95 <= BUDGET_MS}


def stages(spec):
    return [("contract_before", "before", spec["contract"]), ("capture", "before", spec["replay"]),
            ("contract_after", "after", spec["contract"]), ("replay", "after", spec["replay"]),
            ("canary", "after", spec["canary"] * math.ceil(30/len(spec["canary"])))]


def recompute(data):
    spec = data["spec"]
    validate(spec)
    before, after = data["source"], data["candidate"]
    expr = {"before": source_expression(before), "after": source_expression(after)}
    if (replace(before, expr["after"]) != after or data["timeline"] != ORDER
            or data["candidate_sha256"] != sha256(after.encode()).hexdigest()
            or data["status"] != "RESOLVED" or data["budget_ms"] != BUDGET_MS):
        raise ValueError("Inconsistent repair or gate sequence")
    for name, side, cases in stages(spec):
        metrics_now = metrics(data["samples"][name], cases, expr[side])
        if (canonical(metrics_now) != canonical(data["metrics"][name])
                or (not metrics_now["failed"] if side == "before" else not metrics_now["passed"])):
            raise ValueError(f"Invalid gate: {name}")
    return True


def verify(folder):
    folder = Path(folder)
    packet = strict_json((folder / "adaptive.json").read_bytes())
    record = packet["record"]
    signing.authenticate(record, packet["signature"], "adaptive")
    if (folder / "candidate.py").read_bytes() != record["candidate"].encode():
        raise ValueError("Candidate changed")
    if (folder / "repair.diff").read_bytes() != diff(record).encode():
        raise ValueError("Diff changed")
    return recompute(record)


def diff(data):
    return "".join(difflib.unified_diff(data["source"].splitlines(True), data["candidate"].splitlines(True),
                                       fromfile="a/handler.py", tofile="b/handler.py"))


def run(source, spec, output, *, call=generate, offline=False):
    enabled()
    validate(spec)
    expr = {"before": source_expression(source)}
    data = {"status": "ESCALATED", "source": source, "spec": spec, "samples": {}, "metrics": {},
            "budget_ms": BUDGET_MS, "timeline": [], "scope": "loopback shadow canary, review only"}
    folder = Path(output) / uuid.uuid4().hex[:12]
    folder.mkdir(parents=True)
    try:
        for name, side, cases in stages(spec):
            enabled()
            if name == "contract_after":
                data["timeline"].append("FAULT_REPRODUCED")
                candidate, origin = propose(source, spec["contract"], spec["issue"], call=call, offline=offline)
                expr["after"] = source_expression(candidate)
                data.update(candidate=candidate, repair=origin, candidate_sha256=sha256(candidate.encode()).hexdigest())
                data["timeline"].append("PROPOSED")
            if name == "canary":
                data["timeline"].append("CANARY_STARTED")
            # Replay the captured request bodies. The oracle stays outside the model.
            workload = data["samples"]["capture"] if name == "replay" else cases
            rows = probes(expr[side], workload)
            data["samples"][name] = rows
            summary = metrics(rows, cases, expr[side])
            data["metrics"][name] = summary
            if (not summary["failed"] if side == "before" else not summary["passed"]):
                raise ValueError(f"Gate blocked at {name}")
            if name == "contract_after":
                data["timeline"].append("VERIFIED")
            if name == "replay":
                data["timeline"].append("REPLAY_PASSED")
        data["timeline"].extend(["RECOVERY_DECISION", "RESOLVED"])
        data["status"] = "RESOLVED"
        recompute(data)
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException, RuntimeError) as exc:
        data["status"] = "ESCALATED"
        data["timeline"].append("ESCALATED")
        data["reason"] = str(exc)[:240]
    if "candidate" in data:
        (folder / "candidate.py").write_bytes(data["candidate"].encode())
        (folder / "repair.diff").write_bytes(diff(data).encode())
    packet = {"record": data, "signature": signing.sign(data, "adaptive")}
    (folder / "adaptive.json").write_bytes(canonical(packet))
    if data["status"] == "RESOLVED":
        verify(folder)
    return data, folder


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?")
    parser.add_argument("cases", type=Path, nargs="?")
    parser.add_argument("--output", type=Path, default=Path("runs/adaptive"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args(argv)
    if args.verify:
        print(json.dumps({"verified": verify(args.verify)}))
        return 0
    if not args.source or not args.cases or args.source.stat().st_size > 2048 or args.cases.stat().st_size > 200000:
        parser.error("Supply a bounded Python source and a JSON case file")
    data, folder = run(args.source.read_text("utf8"), strict_json(args.cases.read_bytes()),
                       args.output, offline=args.offline)
    print(json.dumps({**{k:v for k,v in data.items() if k not in ("source","spec","samples")}, "folder": str(folder)}, indent=2))
    return 0 if data["status"] == "RESOLVED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
