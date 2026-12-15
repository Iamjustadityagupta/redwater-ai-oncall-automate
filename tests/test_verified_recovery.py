"""The normal launcher and API must produce evidence on a provider outage."""
import importlib
import time
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

import start

api = importlib.import_module("apps.public-api.main")


@pytest.fixture
def local_api(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "RUNS", tmp_path)
    monkeypatch.setattr(api, "STATE", dict(busy=False, incident=None, error=None))
    monkeypatch.setattr(api.gateway, "_COOLDOWNS", {})
    monkeypatch.setenv("GEMINI_API_KEY", "mock-for-local-test")
    monkeypatch.setenv("GEMINI_FREE_PROJECT_CONFIRMED", "true")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("OLLAMA_ENABLED", "true")
    with TestClient(api.app, headers={"Authorization": "Bearer " + api.TOKEN}) as client:
        yield client


def completed(client):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        state = client.get("/v1/state").json()
        if not state["busy"]:
            assert not state["error"]
            return state["incident"]
        time.sleep(.05)
    pytest.fail("The incident worker did not finish")


def check_recovery(client, incident):
    assert incident["status"] == "RESOLVED", incident.get("error")
    assert not any(row["stage"] == "ESCALATED" for row in incident["timeline"])
    assert [w["error_rate"] for w in incident["alert_windows"]] == [.5, .5]
    assert 'item.get("quantity", 1)' in incident["repair"]["diff"]
    assert incident["repair"]["patch_provider"] == "deterministic-fixture"
    assert incident["repair"]["model_generated"] is False
    assert incident["after_tests"]["baseline"] == {"exit_code": 1, "contract_marker": True}
    assert incident["after_tests"]["candidate"] == {"exit_code": 0, "contract_marker": True}
    assert incident["after_tests"]["passed"]
    assert incident["recovery"]["correct_responses"] == incident["recovery"]["requests"] >= 30
    assert incident["recovery"]["error_rate"] == 0
    assert incident["recovery_proof"]["decision"] == "PASS"
    proof = client.get("/v1/proofs/" + incident["id"]).json()
    assert proof["integrity"]["valid"] and proof["recomputed"]["valid"]
    assert proof["recomputed"]["decision"] == "PASS"


@pytest.mark.parametrize("provider,reason", [
    ("ollama", "Ollama connection refused on 127.0.0.1:11434. Open Ollama and retry."),
    ("gemini", "Provider HTTP 503; check model access, quota or backend"),
    ("gemini", "Transient failure cooldown active"),
])
def test_api_without_fallback_field(local_api, monkeypatch, provider, reason):
    # A client from before the fallback option existed sends neither flag.
    call = Mock(side_effect=api.gateway.AIError(reason))
    monkeypatch.setattr(api.gateway, "call", call)
    body = {"provider": provider, "sandbox": "local", "consent_external": provider == "gemini"}
    assert local_api.post("/v1/incidents/run", json=body).status_code == 202
    incident = completed(local_api)
    assert call.call_count == 1
    assert reason in incident["fallback_reason"]
    assert incident["provider"] == provider
    check_recovery(local_api, incident)


def test_one_click_local_recovery(local_api, monkeypatch):
    call = Mock(side_effect=AssertionError("Local recovery must not request a model"))
    monkeypatch.setattr(api.gateway, "call", call)
    assert start.start_checkout(api)["accepted"]
    assert local_api.post("/v1/incidents/run", json={}).status_code == 409
    incident = completed(local_api)
    call.assert_not_called()
    assert incident["provider"] == "offline"
    assert incident["recovery_plan"]["sandbox"] == "local"
    assert "fallback_reason" not in incident
    assert len(local_api.get("/v1/history").json()) == 1
    check_recovery(local_api, incident)


def test_no_implicit_cloud_consent(local_api, monkeypatch):
    call = Mock()
    monkeypatch.setattr(api.gateway, "call", call)
    assert local_api.post("/v1/incidents/run", json={"provider": "gemini"}).status_code == 400
    call.assert_not_called()
    assert not api.STATE["busy"] and api.STATE["incident"] is None
