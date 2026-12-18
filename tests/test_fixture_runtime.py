"""The hosted worker separates fresh verification, retrieval and Docker CI receipts."""
import importlib
import json
import pytest

from oncall import fixture_runtime as runtime
from oncall import hackdays, orchestrator
from fastapi.testclient import TestClient


@pytest.mark.parametrize("scenario", sorted(runtime.ADVICE))
def test_bound_reports_and_matching(scenario):
    path = runtime.CATALOG / scenario
    digest = hackdays.semantic(path / "broken", path / "healthy", path / "contract.py")["approval_sha256"]
    assert runtime.receipt("docker", scenario, digest) is None  # reference bytes never authorize generated edits
    digest = runtime.expected_digest(scenario)
    assert set(runtime.archive()) == {"docker"}
    for engine in runtime.archive():
        report = runtime.receipt(engine, scenario, digest)
        assert report and report["engine"] == engine
        assert runtime.receipt(engine, scenario, "0" * 64) is None
    text = (path / "broken" / "app.py").read_text(encoding="utf8")
    diag = runtime.diagnose({"records": [{"id": "A1", "text": text}]})
    assert diag["ai_review"]["matched_scenario"] == scenario
    assert diag["evidence_ids"] == ["A1"]


def test_irrelevant_evidence():
    result = runtime.diagnose({"records": [{"id": "A1", "text": "A completely unrelated event"}]})
    assert not result["ai_review"]["matched_scenario"]
    assert not result["evidence_ids"]


def test_operator_metadata_and_disabled_cloud(monkeypatch):
    api = importlib.import_module("apps.public-api.main")
    mod = importlib.import_module("apps.public-api.operator_sessions")
    monkeypatch.setenv("OLLAMA_ENABLED", "false")
    monkeypatch.setenv("DOCKER_MODEL_RUNNER_ENABLED", "false")
    monkeypatch.setattr(api, "HOSTED", True)
    monkeypatch.setattr(api.orchestrator, "doctor", lambda: dict(docker_ready=False, image_ready=False))
    app = api.FastAPI()
    app.include_router(mod.operator_sessions())
    with TestClient(app) as c:
        base = "/v1/operator"
        boot = c.post(base + "/session").json()
        assert set(boot["providers"]) == {"auto", "offline", "local", "ollama", "docker-model"}
        assert len(boot["scenarios"]) == 6
        assert boot["options"]["docker"]["ready"] is False
        assert set(boot["options"]["checks"]["docker"]["scenarios"]) == set(runtime.ADVICE)
        c.headers["authorization"] = "Bearer " + boot["session"]
        for name in ("gemini", "gemini-alt"):
            assert c.post(base + "/incidents/run", json={"provider":name,"consent_external":True}).status_code == 400
        for body in [{"sandbox":"docker"}, {"sandbox":"docker-ci", "simulate_bad_patch":True},
                     {"provider":"ollama"}, {"provider":"docker-model"}, {"provider":"ollama","allow_fixture_fallback":False}]:
            assert c.post(base + "/incidents/run", json=body).status_code == 409
        assert c.post(base + "/ai/test-gemini", json={}).status_code == 404
        sample = {"records": [{"id":"A1","text":"ERROR checkout KeyError quantity"}]}
        diag = c.post(base + "/ai/analyze", json={"provider":"local","evidence":sample}).json()
        assert diag["ai_review"]["matched_scenario"] == "null-pointer-deploy"


def test_fresh_contract_plus_docker_receipt(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_ENABLED", "false")
    monkeypatch.setenv("DOCKER_MODEL_RUNNER_ENABLED", "false")
    # Exercise the actual published Docker run, without linking to a previous healthy tree.
    digest = runtime.expected_digest("null-pointer-deploy")
    assert runtime.receipt("docker", "null-pointer-deploy", digest)
    run, directory = orchestrator.run_incident("null-pointer-deploy", output=tmp_path,
        hosted=True, provider="auto", sandbox="docker-ci")
    assert run["docker_receipt"]["approval_sha256"] == run["repair"]["approval_sha256"]
    assert run["diagnosis"]["mode"] == "local-retrieval"
    assert run["diagnosis"]["ai_review"]["matched_scenario"] == "null-pointer-deploy"
    assert run["after_tests"]["runner"] == "bounded_ast_interpreter"
    assert run["after_tests"]["passed"]
    assert "model_reviews" not in run
    assert not run["repair"]["model_generated"]
    assert run["status"] == "RESOLVED" and run["proof_recomputed"]["decision"] == "PASS"
    assert json.loads((directory / "incident.json").read_text(encoding="utf8"))["docker_receipt"] == run["docker_receipt"]

    from oncall.proof import seal
    record = json.loads((directory / "incident.json").read_bytes())
    record["docker_receipt"]["run"] = "1234"
    (directory / "incident.json").write_bytes(json.dumps(record).encode())
    seal(directory)
    assert not orchestrator.recalculate(directory)["valid"]


@pytest.mark.parametrize("field,invalid", [
    ("image","python:latest"), ("execution_id",""), ("approval_sha256","f"*64),
    ("candidate",{"contract_marker":True,"exit_code":False}),
    ("baseline",{"contract_marker":False,"exit_code":1}),
])
def test_ci_receipts_fail_closed(field, invalid):
    name = "wrong-env-config"
    record = runtime.archive()["docker"]["results"][name]
    assert not runtime.valid_result({**record,field:invalid}, runtime.expected_digest(name))


def test_ineligible_drill_never_starts(tmp_path):
    with pytest.raises(ValueError,match="Docker CI"):
        orchestrator.run_incident("null-pointer-deploy",tmp_path,sandbox="docker-ci",simulate_bad_patch=True)
    assert not list(tmp_path.iterdir())
