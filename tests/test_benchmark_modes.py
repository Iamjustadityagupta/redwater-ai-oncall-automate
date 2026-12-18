from unittest.mock import Mock
import importlib
from fastapi.testclient import TestClient
from oncall import orchestrator as orch

api = importlib.import_module("apps.public-api.main")


def test_benchmark_provider_boundary(monkeypatch):
    worker = Mock()
    monkeypatch.setattr(api, "STATE", dict(busy=False, incident=None, error=None))
    monkeypatch.setattr(api, "benchmark_worker", worker)
    with TestClient(api.app, headers={"Authorization": "Bearer "+api.TOKEN}) as client:
        for bad in [{"provider":"gemini"}, {"allow_external":True}]:
            assert client.post("/v1/benchmark", json=bad).status_code == 422
        assert client.post("/v1/benchmark", json={"provider":"ollama"}).json()["provider"] == "ollama"
        assert client.post("/v1/benchmark").status_code == 409
    worker.assert_called_once_with("ollama")


def test_partial_model_run_has_no_false_credits(monkeypatch, tmp_path):
    calls, progress = [], []
    def incident(scenario, **kw):
        calls.append(kw["provider"])
        i = len(calls)
        return dict(id=str(i), status="ROLLED_BACK" if i==7 else "RESOLVED",
                    replay={"passed":True}, proof_integrity={"valid":i!=1}, proof_recomputed={"valid":True, "decision":"PASS"},
                    recovery_proof={"passed":True}, after_tests={"passed":True},
                    diagnosis={"diagnosed_correctly":None},
                    repair={"patch_provider":"source-rewrite" if i==2 else "ollama"},
                    elapsed_seconds=100 if i==1 else 3, assumed_human_baseline_seconds=500), tmp_path
    monkeypatch.setattr(orch, "run_incident", incident)
    report=orch.run_benchmark(tmp_path,provider="ollama",progress=lambda *v:progress.append(v))
    assert calls == ["ollama"]*6+["offline"]
    assert report["diagnosis_accuracy_pct"] is None
    assert report["resolved_end_to_end"] == 5 and report["ollama_verified"] == 4
    assert report["mean_resolution_seconds"] == 3
    assert not orch.benchmark_passed(report)
    assert [x[0] for x in progress] == list(range(7))


def test_local_model_scope():
    import pytest
    original = "def process(payload):\n    return payload['quantity']\n"
    orch.validate_model_scope(original, original.replace("payload['quantity']", "payload.get('quantity', 1)"))
    for change in [original+"extra = 1\n", original.replace("return", "import math\n    return"),
                   original.replace("return", "print(1)\n    return")]:
        with pytest.raises(ValueError):
            orch.validate_model_scope(original, change)


def test_ollama_checkout_transport_and_recovery(monkeypatch, tmp_path):
    import json
    monkeypatch.setattr(orch.gateway, "analyze", lambda *a, **kw: {"suspected_cause": "Missing quantity"})
    def reply(url, headers, payload):
        assert url == "http://127.0.0.1:11434/api/chat"
        patch = dict(summary="Default missing quantity to one", evidence_ids=["SOURCE","ISSUE"],
                     before='quantity = item["quantity"]', after='quantity = item.get("quantity", 1)')
        return dict(done=True,done_reason="stop",message=dict(content=json.dumps(patch)))
    incident, _ = orch.run_incident("null-pointer-deploy", output=tmp_path, provider="ollama", ai_send=reply)
    assert incident["status"] == "RESOLVED", incident.get("error")
    assert incident["repair"]["patch_provider"] == "ollama"
    assert incident["diagnosis"]["diagnosed_correctly"] is None
