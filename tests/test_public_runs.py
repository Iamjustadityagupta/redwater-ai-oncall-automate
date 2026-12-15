"""Public synthetic service must never inherit the operator's permissions or data."""
import importlib
import time

from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_public_pricing_isolated(monkeypatch):
    app = FastAPI()
    app.include_router(importlib.import_module("apps.public-api.public_runs").router())
    payload = {"scenario_id": "wrong-env-config"}
    with TestClient(app) as client:
        for field, value in [("provider","gemini"), ("repo","owner/repo"),
                             ("notify_n8n", True), ("allow_external", True),
                             ("scenario_id", "unknown"), ("drill", "custom")]:
            assert client.post("/v1/public/runs", json={**payload, field:value}).status_code == 422
        monkeypatch.setenv("AEGIS_DISABLE_REMEDIATION", "1")
        assert client.post("/v1/public/runs", json=payload).status_code == 403
        monkeypatch.delenv("AEGIS_DISABLE_REMEDIATION")
        assert client.get("/v1/public/capabilities").json()["synthetic_runs"]
        response = client.post("/v1/public/runs", json=payload)
        assert response.status_code == 202
        assert client.post("/v1/public/runs", json=payload).status_code == 409
        url = "/v1/public/runs/" + response.json()["job"]
        assert client.get(url+"x").status_code == 404
        deadline = time.monotonic()+70
        while time.monotonic() < deadline:
            state = client.get(url).json()
            if not state["busy"]:
                break
            time.sleep(.25)
        assert not state["busy"] and not state["error"]
        run = state["incident"]
        assert run["service"] == "pricing" and run["status"] == "RESOLVED"
        assert run["provider"] == "offline" and run["after_tests"]["passed"]
        # Faster workers may finish 30 probes before the minimum observation window.
        measured = run["recovery"]
        assert measured["correct_responses"] == measured["requests"] >= 30
        assert measured["observation_seconds"] >= 1.0 and measured["server_errors"] == 0
        assert run["canary"]["reference"]["requests"] == 4 * measured["requests"]
        assert not ({"evidence", "sponsor_receipts", "error", "folder"} & set(run))
        verification = client.get(url+"/proof").json()
        assert verification["integrity"]["valid"]
        assert verification["recomputed"]["valid"] and verification["recomputed"]["decision"] == "PASS"
