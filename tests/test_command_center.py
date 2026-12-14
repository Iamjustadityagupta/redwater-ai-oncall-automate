import importlib
import json
from pathlib import Path
import shutil

from fastapi.testclient import TestClient
import pytest

from oncall import orchestrator as o

api = importlib.import_module("apps.public-api.main")
ROOT = Path(__file__).resolve().parents[1] / "demo/verified-runs"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "RUNS", tmp_path)
    with TestClient(api.app, headers={"Authorization": "Bearer " + api.TOKEN}) as http:
        yield http


def test_rehearsal_separated_from_history(client):
    assert client.get("/v1/rehearsal", headers={"Authorization":"invalid"}).status_code == 401
    rows = client.get("/v1/rehearsal").json()
    assert len(rows) == 7
    assert rows[-1]["rollback"]["correct_responses"] == 10
    assert client.get("/v1/history").json() == []


def test_history_rechecks_evidence(client, tmp_path):
    source = next(ROOT.glob("*/rollback-samples.json")).parent
    folder = tmp_path / source.name
    shutil.copytree(source, folder)
    assert client.get("/v1/history").json()[0]["proof_recomputed"]["valid"]
    (folder / "repair.diff").write_text("changed")
    row = client.get("/v1/history").json()[0]
    assert not row["proof_integrity"]["valid"]
    o.seal(folder)
    assert not o.recalculate(folder)["valid"]


@pytest.mark.parametrize("route", ["runs", "benchmark", "monitor/fault", "incidents/run"])
def test_emergency_brake(client, monkeypatch, route):
    monkeypatch.setenv("AEGIS_DISABLE_REMEDIATION", "1")
    assert client.post("/v1/" + route, json={}).status_code == 403


def test_model_context():
    row = dict(requests=10, server_errors=1, failed_assertions=2, p95_latency_ms=134)
    record = o.observation_record([row, row], 100)
    clean = o.gateway.clean_evidence({"records": [record]})
    assert "Window 2" in clean["records"][0]["text"]
    assert "134 ms" in record["text"] and "100 ms" in record["text"]
    assert "scenario" not in record["text"]
