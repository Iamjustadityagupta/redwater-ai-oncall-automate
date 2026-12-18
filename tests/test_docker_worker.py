"""Live catalog execution, strict request binding and no silent host fallback."""
import json
import secrets
import shutil
import threading
import time
from urllib import error, request

import pytest

from oncall import docker_contract as client, docker_worker as worker


@pytest.fixture(scope="module")
def catalog(tmp_path_factory):
    root = tmp_path_factory.mktemp("verification") / "catalog"
    shutil.copytree(worker.CATALOG, root, ignore=shutil.ignore_patterns("__pycache__"))
    worker.prepare(root)
    return worker.inventory(root)


@pytest.fixture()
def verifier(catalog, monkeypatch):
    monkeypatch.setenv("AEGIS_DOCKER_SECRET", secrets.token_hex(32))
    monkeypatch.setenv("AEGIS_DOCKER_URL", "https://test-worker.onrender.com")
    with worker.ThreadingHTTPServer(("127.0.0.1", 0), worker.Handler) as server:
        server.catalog = catalog
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{server.server_port}"
        original = client.exchange
        monkeypatch.setattr(client, "exchange", lambda _, raw, timeout: original(url, raw, timeout))
        try:
            yield url
        finally:
            server.shutdown()
            thread.join()


def test_every_contract_and_negative_drill(catalog, verifier):
    ids = set()
    for digest, (_, candidate, _) in catalog.items():
        data = client.verify(digest)
        assert data["runner"] == "hosted_docker_container"
        assert data["approval_sha256"] == digest
        assert data["baseline"] == client.FAIL
        assert data["candidate"] == (client.PASS if candidate.name == "synthesized" else client.FAIL)
        assert (data["status"] == "CONTRACT_PASSED_REVIEW_ONLY") == (candidate.name == "synthesized")
        ids.add(data["execution_id"])
    assert len(ids) == 12


def test_reject_untrusted_input(catalog, verifier):
    with pytest.raises(error.HTTPError) as exc:
        request.build_opener(request.ProxyHandler({})).open(verifier + "/verify", b"{}", timeout=5)
    assert exc.value.code == 403
    with pytest.raises(ValueError, match="rejected"):
        client.verify("0" * 64)
    query = {"approval_sha256": next(iter(catalog)), "nonce": "a" * 32, "issued": int(time.time())}
    for extra in ({"path": "app.py"}, {"command": "test"}, {"issued": 0}):
        with pytest.raises(ValueError):
            worker.execute({**query, **extra}, catalog)


def test_refuse_stale_receipt_and_wrong_markers(monkeypatch):
    monkeypatch.setenv("AEGIS_DOCKER_SECRET", secrets.token_hex(32))
    monkeypatch.setenv("AEGIS_DOCKER_URL", "https://test-worker.onrender.com")
    for invalid in ({"request": {}}, {"runner": "local"}, {"candidate": {}},
                    {"baseline": client.PASS}, {"candidate": {"exit_code": False, "contract_marker": True}}):
        def reply(url, raw, timeout):
            return {"runner": client.RUNNER, "request": json.loads(raw), "baseline": client.FAIL,
                    "candidate": client.PASS, "execution_id": "b"*32, **invalid}
        monkeypatch.setattr(client, "exchange", reply)
        with pytest.raises(ValueError):
            client.verify("f"*64)


def test_live_verification_and_blocked_patch(verifier, tmp_path, monkeypatch):
    import importlib
    from oncall import orchestrator
    api = importlib.import_module("apps.public-api.main")
    monkeypatch.setenv("OLLAMA_ENABLED", "false")
    monkeypatch.setenv("DOCKER_MODEL_RUNNER_ENABLED", "false")
    monkeypatch.setattr(orchestrator, "_run_contract", lambda *a, **kw: pytest.fail("local fallback"))
    assert api.docker_setup()["mode"] == "hosted"
    api.validate_options(api.IncidentRun(sandbox="docker", provider="auto"))
    for bad in (False, True):
        run, folder = orchestrator.run_incident("null-pointer-deploy", provider="auto", hosted=True,
                                                sandbox="docker", output=tmp_path, simulate_bad_patch=bad)
        report = json.loads((folder / "proposal" / "verification.json").read_text())
        assert report["execution_id"] == run["after_tests"]["execution_id"]
        assert report["approval_sha256"] == run["repair"]["approval_sha256"]
        assert run["after_tests"]["runner"] == client.RUNNER
        assert run["after_tests"]["passed"] is not bad
        assert "model_reviews" not in run and "docker_receipt" not in run
        if bad:
            assert run["status"] == "ESCALATED" and not run.get("canary")
        else:
            assert run["status"] == "RESOLVED" and run["proof_recomputed"]["decision"] == "PASS"
            assert run["proof_integrity"]["valid"]


def test_worker_failure_never_uses_local_verification(verifier, tmp_path, monkeypatch):
    from oncall import orchestrator
    def unavailable(*args):
        raise ValueError("Docker worker unavailable")
    monkeypatch.setattr(client, "exchange", unavailable)
    monkeypatch.setattr(orchestrator, "_run_contract", lambda *a, **kw: pytest.fail("local fallback"))
    run, _ = orchestrator.run_incident("wrong-env-config", provider="offline", hosted=True,
                                       sandbox="docker", output=tmp_path)
    assert run["status"] == "ESCALATED" and "Docker worker unavailable" in run["error"]
    assert not run.get("recovery_proof")
