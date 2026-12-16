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
        assert data["candidate"] == (client.PASS if candidate.name == "healthy" else client.FAIL)
        assert (data["status"] == "CONTRACT_PASSED_REVIEW_ONLY") == (candidate.name == "healthy")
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
