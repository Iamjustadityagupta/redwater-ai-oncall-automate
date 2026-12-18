"""Dedicated Docker service for the six bundled synthetic incidents.

The API selects immutable fixtures by digest. No paths, commands or source
are ever accepted. Both tests execute again in separate Python processes.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import threading
import time

from . import hackdays
from .repair_rules import synthesize
from .docker_contract import RUNNER, encode, sign

CATALOG = Path(__file__).resolve().parents[1] / "demo" / "fault-injection" / "catalog"
SLOTS = threading.BoundedSemaphore(2)


def prepare(root=CATALOG):
    """Generate the failure drill at image build time, before dropping privileges."""
    for folder in root.glob("*/broken"):
        repair = folder.parent / "synthesized"
        repair.mkdir(exist_ok=True)
        source = (folder / "app.py").read_text("utf8")
        (repair / "app.py").write_bytes(synthesize(source)[0].encode())
        drill = folder.parent / "ineffective"
        drill.mkdir(exist_ok=True)
        data = (folder / "app.py").read_text("utf8") + "\n# simulated ineffective patch\n"
        (drill / "app.py").write_bytes(data.encode())


def inventory(root=CATALOG):
    catalog = {}
    for scenario in sorted(root.glob("*/scenario.json")):
        folder = scenario.parent
        for candidate in ("synthesized", "ineffective"):
            paths = (folder / "broken", folder / candidate, folder / "contract.py")
            digest = hackdays.semantic(*paths)["approval_sha256"]
            catalog[digest] = paths
    if len(catalog) != 12:
        raise ValueError("Expected six repairs and six failure drills")
    return catalog


def run_test(contract, source):
    if os.getenv("AEGIS_DOCKER_WORKER") == "1" and Path("/verifier").resolve() == CATALOG.parents[2]:
        args = [sys.executable, "-I", "-S", "-B", str(contract), str(source)]
    else:
        # Integration tests may instantiate the protocol worker outside Docker.
        from .safe_runner import command
        args = command(source / "app.py", contract=contract)
    test = subprocess.run(args,
                          env={}, cwd=source, capture_output=True, text=True, timeout=12)
    marker = {0: "AEGIS_CONTRACT_PASS", 1: "AEGIS_CONTRACT_FAIL"}.get(test.returncode)
    return {"exit_code": test.returncode, "contract_marker": marker in test.stdout.splitlines()}


def execute(query, catalog):
    if (not isinstance(query, dict) or set(query) != {"approval_sha256", "nonce", "issued"}
            or type(query["issued"]) is not int or abs(time.time() - query["issued"]) > 120
            or not isinstance(query["nonce"], str) or not re.fullmatch("[a-f0-9]{32}", query["nonce"])
            or not isinstance(query["approval_sha256"], str) or query["approval_sha256"] not in catalog):
        raise ValueError("Unknown or invalid Docker job")
    original, candidate, contract = catalog[query["approval_sha256"]]
    if hackdays.semantic(original, candidate, contract)["approval_sha256"] != query["approval_sha256"]:
        raise ValueError("Image contents changed")
    return {"request": query, "execution_id": secrets.token_hex(16), "runner": RUNNER,
            "baseline": run_test(contract, original), "candidate": run_test(contract, candidate)}


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, *args):
        pass

    def send_json(self, status, data):
        raw = encode(data)
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        if status == 200 and self.command == "POST":
            self.send_header("X-Aegis-Signature", sign(b"response", raw))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/health":
            self.send_json(200, {"runner": RUNNER, "scenarios": len(self.server.catalog) // 2})
        else:
            self.send_json(404, {})

    def do_POST(self):
        if self.path != "/verify":
            return self.send_json(404, {})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 512 or "Transfer-Encoding" in self.headers:
                return self.send_json(400, {})
            raw = self.rfile.read(size)
            if not hmac.compare_digest(self.headers.get("X-Aegis-Signature", ""), sign(b"request", raw)):
                return self.send_json(403, {})
            if not SLOTS.acquire(blocking=False):
                return self.send_json(429, {})
            try:
                response = execute(json.loads(raw), self.server.catalog)
            finally:
                SLOTS.release()
        except (ValueError, TypeError):
            return self.send_json(400, {})
        except (OSError, subprocess.TimeoutExpired):
            return self.send_json(503, {})
        self.send_json(200, response)


def main():
    if sys.argv[1:] == ["--prepare"]:
        prepare()
        inventory()
        return
    if os.getenv("AEGIS_DOCKER_WORKER") != "1" or os.getuid() == 0:
        raise RuntimeError("Start the dedicated non-root Docker image")
    sign(b"startup", b"")
    server = ThreadingHTTPServer(("0.0.0.0", int(os.getenv("PORT", "10000"))), Handler)
    server.catalog = inventory()
    print("Docker verifier ready for six synthetic services", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
