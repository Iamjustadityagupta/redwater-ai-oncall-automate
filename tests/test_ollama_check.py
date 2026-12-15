import importlib
from fastapi.testclient import TestClient

api = importlib.import_module("apps.public-api.main")


def test_ollama_generation_check(monkeypatch):
    monkeypatch.setattr(api,"STATE",{"busy":False})
    monkeypatch.setattr(api.gateway,"cooldown",lambda *args:0)
    listing = {"ollama":{"state":"UNREACHABLE"}}
    monkeypatch.setattr(api.gateway,"probe_local",lambda:listing)
    calls=[]
    def reply(cfg,prompt,**kwargs):
        calls.append((cfg.provider,prompt))
        return {"ready":True},{}
    monkeypatch.setattr(api.gateway,"call",reply)
    path="/v1/ai/test-ollama"
    with TestClient(api.app) as client:
        assert client.post(path).status_code==401
        client.headers["Authorization"]="Bearer "+api.TOKEN
        assert "11434" in client.post(path).json()["message"]
        listing["ollama"]["state"]="MODEL_NOT_LISTED"
        assert not client.post(path).json()["ok"]
        assert not calls
        listing["ollama"]["state"]="MODEL_LISTED"
        assert client.post(path).json()["ok"]
        assert calls==[("ollama",'Return exactly this JSON object {"ready":true}')]
        api.STATE["busy"]=True
        assert client.post(path).status_code==409


def test_strict_ollama_failure_before_patch(tmp_path,monkeypatch):
    gateway=api.gateway
    def unavailable(*args,**kw):
        raise gateway.AIError("Ollama connection refused")
    monkeypatch.setattr(gateway,"call",unavailable)
    incident,_=api.orchestrator.run_incident("null-pointer-deploy",output=tmp_path,provider="ollama",
                                            allow_fixture_fallback=False)
    assert incident["status"]=="ESCALATED"
    assert "connection refused" in incident["diagnosis"]["ai_reason"]
    assert not incident.get("repair") and not incident.get("recovery_proof")
    assert incident["proof_integrity"]["valid"]
    assert not incident["proof_recomputed"]["valid"]
