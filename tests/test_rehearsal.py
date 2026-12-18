import json
from unittest.mock import patch

import pytest

from oncall import orchestrator as o


def test_emergency_stop_before_side_effects(monkeypatch, tmp_path):
    monkeypatch.setenv("AEGIS_DISABLE_REMEDIATION", "1")
    with pytest.raises(PermissionError):
        o.run_incident("null-pointer-deploy", output=tmp_path)
    assert not list(tmp_path.iterdir())


def test_candidate_boundary():
    source = (o.CATALOG_DIR / "null-pointer-deploy/broken/app.py").read_text()
    o.check_local_candidate(o.synthesize(source)[0].replace("\n", "\r\n").encode(), source)
    with pytest.raises(PermissionError):
        o.check_local_candidate(b"other", source)


def test_incompatible_drills(tmp_path):
    with pytest.raises(ValueError, match="only one"):
        o.run_incident("null-pointer-deploy", output=tmp_path, simulate_bad_patch=True, simulate_rollback=True)


def test_recompute_and_model_review(tmp_path):
    def prepare(*args, **kwargs):
        return original(*args, **{**kwargs, "provider": "offline"})
    original = o._prepare_proposal
    with patch.object(o.gateway, "analyze", return_value={"suspected_cause": "Unverified hypothesis"}), \
         patch.object(o, "_prepare_proposal", side_effect=prepare):
        run, folder = o.run_incident("null-pointer-deploy", output=tmp_path, sandbox="local", provider="ollama")
    assert run["diagnosis"]["diagnosed_correctly"] is None
    assert run["status"] == "RESOLVED"
    assert o.recalculate(folder)["valid"]
    record = folder / "incident.json"
    run["latency_budget_ms"] = 1000
    record.write_text(json.dumps(run), encoding="utf-8")
    o.seal(folder)
    assert not o.recalculate(folder)["valid"]
    (folder / "proposal" / "patch.diff").write_text("changed")
    assert not o.verify_proof(folder)["valid"]


def test_invalid_manifest_shape(tmp_path):
    (tmp_path / "proof-manifest.json").write_text("[]")
    assert not o.verify_proof(tmp_path)["valid"]


def test_only_approved_model_body_is_accepted():
    original = (o.CATALOG_DIR / "null-pointer-deploy/broken/app.py").read_text()
    fixed = o.synthesize(original)[0]
    o.check_local_candidate((fixed+'# comment').encode(), original)
    for changed in (fixed.replace('1)', '2)'), fixed+'extra = 0', original):
        with pytest.raises(PermissionError):
            o.check_local_candidate(changed.encode(), original)
