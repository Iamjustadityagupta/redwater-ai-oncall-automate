import importlib
import json
import shutil
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from evaluation.replay import verify, recalculate
from oncall.proof import seal

ROOT = Path(__file__).resolve().parents[1] / "demo" / "verified-runs"


def test_portable_drills():
    assert len(verify(ROOT)) == 7


@pytest.mark.parametrize("mutation", ["bad_sample", "missing_file", "false_pass", "invalid_duration", "wrong_share"])
def test_inconsistent_evidence_even_after_reseal(tmp_path, mutation):
    source = next(p.parent for p in ROOT.glob("*/rollback-samples.json"))
    folder = tmp_path / "copy"
    shutil.copytree(source, folder)
    name = {"bad_sample": "rollback-samples.json", "missing_file": "rollback-samples.json",
            "false_pass": "incident.json"}.get(mutation, "canary-samples.json")
    path = folder / name
    data = json.loads(path.read_text())
    if mutation == "bad_sample":
        data[0]["correct_total"] = False
    elif mutation == "missing_file":
        path.unlink()
    elif mutation == "false_pass":
        data["recovery_proof"]["passed"] = True
    elif mutation == "invalid_duration":
        data["candidate"]["observation_seconds"] = float("inf")
    else:
        data["candidate_share"] = 0.95
    if path.exists():
        path.write_text(json.dumps(data))
    seal(folder)
    assert not recalculate(folder)["valid"]


def test_api_drill_boundary(monkeypatch):
    api = importlib.import_module("apps.public-api.main")
    with TestClient(api.app, headers={"Authorization": "Bearer " + api.TOKEN}) as client:
        url = "/v1/incidents/run"
        assert client.post(url, json={"simulate_bad_patch": True, "simulate_rollback": True}).status_code == 400
        monkeypatch.setenv("AEGIS_DISABLE_REMEDIATION", "1")
        assert client.post(url, json={}).status_code == 403
