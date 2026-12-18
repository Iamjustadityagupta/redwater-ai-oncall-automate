import importlib
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from oncall import orchestrator as orch

api = importlib.import_module("apps.public-api.main")


def test_inline_notify_and_integrity(tmp_path, monkeypatch):
    monkeypatch.setenv("AEGIS_N8N_WEBHOOK", "http://127.0.0.1:1234/test")
    monkeypatch.setenv("AEGIS_N8N_TOKEN", "local-test")
    sent = []
    inc, folder = orch.run_incident(
        "division-zero-crash", output=tmp_path, sandbox="local",
        allow_external=True, notify_n8n=True,
        notify_send=lambda url, data, headers: sent.append(data))
    assert inc["sponsor_receipts"]["n8n"]["status"] == "WEBHOOK_ACCEPTED"
    assert len(sent) == 1 and sent[0]["status"] == inc["status"] == "RESOLVED"
    assert orch.verify_proof(folder)["valid"]
    (folder / "repair.diff").write_text("modified")
    with pytest.raises(ValueError, match="integrity"):
        orch.plan_incident_pr(inc["id"], "owner/repo", runs_dir=tmp_path)


def test_changed_staging_input_cannot_reuse_approval(tmp_path):
    scenario = orch.load_scenario("division-zero-crash")
    folder = tmp_path / "proposal"
    manifest = orch._prepare_proposal(scenario, folder)
    for name in ("baseline", "candidate"):
        (folder / name / "extra.py").write_text("flag = True")
    with pytest.raises(ValueError, match="contents changed"):
        orch._verify_proposal(folder, scenario["folder"] / "contract.py",
                              manifest["approval_sha256"], sandbox="local")


def test_candidate_command_and_mutation(tmp_path):
    (tmp_path / "candidate").mkdir()
    app = tmp_path / "candidate" / "candidate app.py"
    source = orch.load_scenario("wrong-env-config")["folder"] / "broken/app.py"
    app.write_text(orch.synthesize(source.read_text())[0])
    expected = orch._sha(app.read_bytes())
    from conftest import run_local_cases
    with patch.object(orch.hd, "keploy_replay", side_effect=run_local_cases) as replay:
        result = orch._replay_candidate("candidate", app, expected)
        assert str(app) in replay.call_args.args[0]
        assert result["candidate_sha256"] == expected
        with pytest.raises(ValueError, match="supervised"):
            orch._replay_candidate("custom", app, expected)
        (tmp_path / "keploy-service.jsonl").unlink()
        replay.side_effect = lambda *a, **kw: app.write_bytes(b"changed")
        with pytest.raises(ValueError, match="during replay"):
            orch._replay_candidate("candidate", app, expected)


def test_benchmark_checks_proof_and_rollback():
    rows = [dict(scenario_id=str(i), status="RESOLVED", proof_valid=True,
                 contract_passed=True, diagnosed_correctly=True, replayed=True, verified=True, grade={"correct": True}) for i in range(6)]
    result = dict(total_incidents=6, runs=rows, rollback_safety_drill={"rolled_back_cleanly": True})
    assert orch.benchmark_passed(result)
    rows[0]["proof_valid"] = False
    assert not orch.benchmark_passed(result)
    rows[0]["proof_valid"] = True
    result["rollback_safety_drill"]["rolled_back_cleanly"] = False
    assert not orch.benchmark_passed(result)


def test_corrupt_benchmark_and_early_approval(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "RUNS", tmp_path)
    (tmp_path / "benchmark-latest.json").write_text("{")
    with TestClient(api.app, headers={"Authorization": "Bearer " + api.TOKEN}) as client:
        assert client.get("/v1/benchmark").json()["available"] is False
        assert client.post("/v1/incidents/run", json={"approve_pr": True, "allow_external": True}).status_code == 400
        assert client.post("/v1/incidents/run", json={"keploy_command": "custom"}).status_code == 422
