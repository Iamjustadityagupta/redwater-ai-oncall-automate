import importlib
import pytest
from fastapi.testclient import TestClient
from oncall import orchestrator as orch

api=importlib.import_module("apps.public-api.main")

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(api, "STATE", {"busy":False})
    for name in ["GEMINI_MODEL","GEMINI_FALLBACK_MODEL","GEMINI_API_KEY","GEMINI_FREE_PROJECT_CONFIRMED"]:
        monkeypatch.delenv(name,raising=False)
    with TestClient(api.app,headers={"Authorization":"Bearer "+api.TOKEN}) as c:
        yield c

def test_cloud_setup_and_probe(client,monkeypatch):
    endpoint="/v1/ai/test-gemini"
    calls=[]
    def stub(url,headers,payload):
        calls.append(url)
        return {"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":'{"ready":true}'}]}}]}
    monkeypatch.setattr(api.gateway,"transport",stub)
    assert not client.get("/v1/ai/setup").json()["gemini"]["configured"]
    monkeypatch.setenv("GEMINI_API_KEY","placeholder-private-value")
    monkeypatch.setenv("GEMINI_FREE_PROJECT_CONFIRMED","true")
    setup=client.get("/v1/ai/setup")
    assert "placeholder-private-value" not in setup.text
    for name in ("gemini","gemini-alt"):
        assert client.post(endpoint,json={"provider":name}).status_code==400
        assert client.post(endpoint,json={"provider":name,"consent_external":True}).json()["ok"]
    assert len(set(calls))==2
    assert len(calls)==2
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL",setup.json()["gemini"]["model"])
    assert not client.get("/v1/ai/setup").json()["gemini-alt"]["configured"]

def test_docker_not_silently_downgraded(client,monkeypatch):
    monkeypatch.setattr(orch,"doctor",lambda:dict(docker_ready=True,image_ready=False))
    assert not client.get("/v1/verification/docker").json()["ready"]
    assert client.post("/v1/incidents/run",json={"sandbox":"docker"}).status_code==409
    assert not api.STATE["busy"]

@pytest.mark.parametrize("mode",["ollama","docker-model","local","auto","gemini","gemini-alt"])
def test_model_failure_falls_back_with_proof(mode,tmp_path,monkeypatch):
    def failed(*args,**kwargs):
        raise orch.gateway.AIError("Controlled outage")
    monkeypatch.setattr(orch.gateway,"analyze",failed)
    monkeypatch.setattr(orch.b68,"prepare",failed)
    run,_=orch.run_incident("null-pointer-deploy",output=tmp_path,provider=mode,
        allow_fixture_fallback=True,consent_external=mode in orch.gateway.CLOUD,sandbox="local")
    assert run["provider"]==mode and run["fallback_reason"]
    assert run["repair"]["patch_provider"]=="deterministic-fixture"
    assert not run["repair"]["model_generated"]
    assert run["after_tests"]["passed"] and run["status"]=="RESOLVED"
    assert run["proof_integrity"]["valid"] and run["proof_recomputed"]["decision"]=="PASS"

def test_bad_patch_stays_blocked(tmp_path,monkeypatch):
    monkeypatch.setattr(orch.gateway,"analyze",lambda *a,**kw:{"suspected_cause":"test"})
    run,_=orch.run_incident("null-pointer-deploy",output=tmp_path,provider="ollama",sandbox="local",
        simulate_bad_patch=True,allow_fixture_fallback=True)
    assert run["status"]=="ESCALATED" and "fallback_reason" not in run
