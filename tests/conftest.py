"""Local stand-in for Keploy's CLI transport. Exercise the generated test set over HTTP."""
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time

import pytest

from oncall import orchestrator


@pytest.fixture
def replay_transport(monkeypatch):
    monkeypatch.setattr(orchestrator.hd, "keploy_replay", run_local_cases)


def run_local_cases(command, consent=False, *, workspace):
    import socket

    assert consent is True
    # Controlled test command produced by the orchestrator, with an ephemeral port.
    args = shlex.split(command, posix=sys.platform != "win32")
    args = [arg.strip('"') for arg in args]
    assert Path(args[4]).resolve() == orchestrator.safe_runner.HERE / "safe_runner.py"
    assert Path(args[0]).resolve() == Path(sys.executable).resolve()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    args[args.index("--port") + 1] = str(port)
    process = subprocess.Popen(args, env=orchestrator.child_env())
    try:
        for _ in range(80):
            try:
                if orchestrator._http_json(port, "/health")[0] == 200:
                    break
            except OSError:
                time.sleep(.05)
        tests = sorted(Path(workspace).glob("keploy/test-set-0/tests/*.yaml"))
        assert tests
        for file in tests:
            spec = json.loads(file.read_text("utf8"))["spec"]
            assert spec["req"]["url"] == "http://127.0.0.1:8080/process"
            status, result = orchestrator._http_json(port, "/process", json.loads(spec["req"]["body"]))
            assert status == spec["resp"]["status_code"] == 200
            assert result == json.loads(spec["resp"]["body"])
        return {"status": "CLI_EXIT_ZERO", "exit_code": 0}
    finally:
        process.terminate()
        process.wait(timeout=8)
