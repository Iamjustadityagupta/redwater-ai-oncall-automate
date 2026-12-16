"""Hosted access tests use synthetic data and no model credentials."""
import importlib
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sessions = importlib.import_module("apps.public-api.operator_sessions")
api = importlib.import_module("apps.public-api.main")
prefix = "/v1/operator"


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("OLLAMA_ENABLED", "false")
    monkeypatch.setenv("DOCKER_MODEL_RUNNER_ENABLED", "false")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = FastAPI()
    app.include_router(sessions.operator_sessions())
    with TestClient(app) as c:
        yield c


def open_workspace(client):
    response = client.post(prefix + "/session")
    assert response.status_code == 200
    data = response.json()
    assert data["scope"] == "operator" and not data["external_actions"]
    assert data["session"] != api.TOKEN
    return {"Authorization": "Bearer " + data["session"]}


def test_judge_capabilities(client):
    assert client.get(prefix + "/state").status_code == 401
    headers = open_workspace(client)
    for path in ("state", "scenarios", "history", "ai/setup", "ai/providers",
                 "ai/local-inventory", "monitor/status", "benchmark"):
        response = client.get(prefix + "/" + path, headers=headers)
        assert response.status_code == 200, path
        assert api.TOKEN not in response.text
    assert len(client.get(prefix + "/scenarios", headers=headers).json()) == 6
    assert set(client.get(prefix + "/ai/providers", headers=headers).json()) == set(api.gateway.MODES) - set(api.gateway.CLOUD)
    assert client.get(prefix + "/history", headers=headers).json() == []
    res = client.post(prefix + "/intake", headers=headers, json={
        "files": [{"name":"checkout.log", "text":"ERROR missing quantity"}],
        "context":{"service":"checkout","symptoms":"failure"}})
    assert res.status_code == 200 and res.json()["records"]
    assert client.get(prefix + "/history", headers=headers).json() == []
    for flag in ("allow_external", "notify_n8n", "approve_pr", "replay_candidate", "repo"):
        value = "owner/repo" if flag == "repo" else True
        assert client.post(prefix + "/incidents/run", json={flag:value}, headers=headers).status_code == 403
    for route in ("/incidents/abc/pr", "/incidents/abc/notify", "/runs"):
        assert client.post(prefix + route, json={}, headers=headers).status_code == 404
    assert client.post(prefix + "/incidents/run", json={"provider":"gemini"}, headers=headers).status_code == 400
    assert client.post(prefix + "/incidents/run", json={"provider":"custom"}, headers=headers).status_code == 422


def test_identical_retries_share_one_job(client, monkeypatch):
    calls = []
    monkeypatch.setattr(sessions.Workspace, "run_incident", lambda self, body: calls.append(body))
    headers = {**open_workspace(client), "Idempotency-Key": "same-submit"}
    path = prefix + "/incidents/run"
    assert client.post(path, headers=headers, json={}).status_code == 202
    assert client.post(path, headers=headers, json={}).json()["replayed"] is True
    assert client.post(path, headers=headers, json={"provider":"auto"}).status_code == 409
    deadline = time.monotonic() + 2
    while not calls and time.monotonic() < deadline:
        time.sleep(.01)
    assert len(calls) == 1


def test_operator_runs_are_isolated(client):
    a, b = open_workspace(client), open_workspace(client)
    assert a != b
    response = client.post(prefix + "/incidents/run", headers=a, json={
        "provider":"ollama","scenario_id":"wrong-env-config","sandbox":"docker-ci"})
    assert response.status_code == 202, response.text
    assert client.post(prefix + "/incidents/run", headers=a, json={}).status_code == 409
    deadline = time.monotonic() + 75
    while time.monotonic() < deadline:
        state = client.get(prefix + "/state", headers=a).json()
        if not state["busy"]:
            break
        time.sleep(.2)
    assert not state["busy"] and not state["error"]
    row = state["incident"]
    assert row["status"] == "RESOLVED", row.get("error")
    assert row["provider"] == "ollama" and row["fallback_reason"]
    assert row["repair"]["patch_provider"] == "deterministic-fixture"
    assert not row["repair"]["model_generated"]
    assert row["docker_receipt"]["approval_sha256"] == row["repair"]["approval_sha256"]
    assert row["model_reviews"][0]["engine"] == "ollama"
    assert client.get(prefix + "/history", headers=a).json()[0]["id"] == row["id"]
    assert client.get(prefix + "/history", headers=b).json() == []
    assert client.get(prefix + "/state", headers=b).json()["incident"] is None
    proof = prefix + "/proofs/" + row["id"]
    assert client.get(proof, headers=a).json()["recomputed"]["decision"] == "PASS"
    assert client.get(proof, headers=b).status_code == 404


def test_expiry_and_emergency_stop(client, monkeypatch):
    headers = open_workspace(client)
    monkeypatch.setenv("AEGIS_DISABLE_REMEDIATION", "1")
    for route in ("/incidents/run", "/benchmark", "/monitor/start", "/monitor/fault"):
        assert client.post(prefix + route, headers=headers, json={}).status_code == 403
    monkeypatch.setattr(sessions, "IDLE", -1)
    assert client.get(prefix + "/state", headers=headers).status_code == 401
