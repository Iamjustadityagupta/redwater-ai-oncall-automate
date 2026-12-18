import copy
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from evaluation import cross_repo
from oncall import adaptive, diagnosis_grade, semantics, signing
from oncall.adaptive_patch import propose, replace
from oncall.expressions import evaluate, parse
from oncall.proof import AuditTrail, seal, verify_proof
from oncall.review_session import ReviewSessions

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT/"samples/adaptive/packing.py").read_text()
SPEC = json.loads((ROOT/"samples/adaptive/packing.json").read_bytes())
EDIT = "(payload['units'] + payload['capacity'] - 1) // payload['capacity']"


@pytest.fixture(autouse=True)
def private_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("AEGIS_KEY_DIR", str(tmp_path/"private"))
    monkeypatch.delenv("AEGIS_SEMANTIC_JUDGE", raising=False)


def test_model_receives_no_holdouts_or_answer():
    provider = Mock(return_value=({"expression":EDIT},"controlled-provider"))
    _, info = propose(SOURCE,SPEC["contract"],SPEC["issue"],call=provider)
    prompt = provider.call_args.args[0]
    assert "10001" not in prompt and "99" not in prompt and "canary" not in prompt
    assert EDIT not in prompt and info["model_generated"] is False


def test_auto_prefers_observations_to_generation():
    source = "def process(payload):\n    return payload['theme']\n"
    rows = [{"payload":{},"expected":"auto"}, {"payload":{"theme":"dark"},"expected":"dark"},
            {"payload":{"theme":False},"expected":False}]
    provider = Mock(side_effect=AssertionError)
    result, info = propose(source, rows, "", call=provider)
    assert "get('theme', 'auto')" in result and not info["model_generated"]
    provider.assert_not_called()
    with pytest.raises(ValueError, match="Ambiguous"):
        propose(source, rows+[{"payload":{"x":2},"expected":"manual"}], "", call=provider)


@pytest.mark.parametrize("expr", ["open('file')", "payload.__class__", "2**64", "sum(payload)",
                                   "0 if True else input()", "1\nimport os", "1 << 200",
                                   "payload.get('k', 1, 2)", "lambda:1", "'a'"*301, "1.5",
                                   "payload['x'] # comment", "False or True", "[x for x in payload]"])
def test_denied_even_in_dead_code(expr):
    with pytest.raises(ValueError):
        replace(SOURCE, expr)


def test_integer_and_string_resource_limits():
    for expr in ["1000000000000 * 1000000000000", "'item' * 10000000000", "True + 1"]:
        with pytest.raises(ValueError):
            evaluate(parse(expr), {})


@pytest.mark.parametrize(("expr","blocked"), [
    ("0","contract_after"),
    ("0 if payload['units'] == 11 else "+EDIT,"replay"),
    ("0 if payload['units'] == 17 else "+EDIT,"canary")
])
def test_wrong_patch_never_resolves(tmp_path, expr, blocked):
    call = lambda *a: ({"expression":expr},"test")
    data, folder = adaptive.run(SOURCE,SPEC,tmp_path,call=call)
    assert data["status"] == "ESCALATED" and blocked in data["reason"]
    assert "RESOLVED" not in data["timeline"]
    if blocked != "canary":
        assert "CANARY_STARTED" not in data["timeline"]
    with pytest.raises(ValueError):
        adaptive.verify(folder)


def test_adaptive_offline_replay_and_authentication(tmp_path):
    data, folder = adaptive.run(SOURCE,SPEC,tmp_path,call=lambda *a:({"expression":EDIT},"test"))
    assert data["status"] == "RESOLVED"
    assert adaptive.verify(folder)
    assert data["metrics"]["canary"]["requests"] >= 30
    data["samples"]["replay"].pop()
    with pytest.raises(ValueError):
        adaptive.recompute(data)
    (folder/"candidate.py").write_bytes(b"changed")
    with pytest.raises(ValueError):
        adaptive.verify(folder)


def test_duplicate_splits_rejected():
    spec = copy.deepcopy(SPEC)
    spec["canary"][0] = spec["contract"][0]
    with pytest.raises(ValueError, match="leaked"):
        adaptive.validate(spec)


def test_five_independent_sources():
    rows = cross_repo.measure()
    assert len({r["repo"] for r in rows}) == 5 and all(r["passed"] for r in rows)
    assert sum(r["held_out"] for r in rows) == 35


@pytest.mark.parametrize(("text","label"), [
    ("The number of units was left out.","missing_quantity"),
    ("A nested payment record reaches arithmetic.","amount_shape"),
    ("The mean has no samples.","empty_average"),
    ("VAT arrived as text.","unparsed_rate"),
    ("The session store never discards old entries.","cache_exhaustion"),
    ("Inventory queries repeat for each product.","repeated_scan"),
    ("Tax parsing was ruled out.",None),
    ("The optional quantity or a full cache",None),
    ("unexplained outage",None)
])
def test_semantic_paraphrases(text,label):
    assert semantics.predict(text)[0] == label


def test_blind_judge_receipt_is_bound_and_citation_required(monkeypatch):
    monkeypatch.setenv("AEGIS_SEMANTIC_JUDGE","ollama")
    def fake(prompt,schema):
        assert "null-pointer-deploy" not in prompt and "correct_label" not in prompt
        return {"cause":"missing_quantity","stance":"affirmed"},"test"
    original = semantics.judge
    mock = Mock(side_effect=lambda text:original(text,call=fake))
    monkeypatch.setattr(semantics,"judge",mock)
    diag = {"suspected_cause":"It needs a count of pieces.", "evidence_ids":[]}
    grade = lambda: diagnosis_grade.grade(diag,[{"id":"T"}],"null-pointer-deploy")
    assert grade()["verdict"] == "uncited" and not mock.called
    diag["evidence_ids"] = ["T"]
    result = grade()
    assert result["correct"] and result["method"] == "local-judge-v2"
    monkeypatch.delenv("AEGIS_SEMANTIC_JUDGE")
    assert diagnosis_grade.grade(diag,[{"id":"T"}],"null-pointer-deploy",replay=True) == result
    diag["suspected_cause"] = "Another report"
    with pytest.raises(ValueError):
        diagnosis_grade.grade(diag,[{"id":"T"}],"null-pointer-deploy",replay=True)


def test_rotation_downgrade_and_file_inventory(tmp_path):
    folder = tmp_path/"incident"
    folder.mkdir()
    event={"stage":"RECORDED"}
    AuditTrail(folder/"audit.jsonl").append(event)
    (folder/"incident.json").write_text(json.dumps({"timeline":[event]}))
    current=seal(folder)
    kid=current["signature"]["key_id"]
    assert kid != signing.rotate()
    assert verify_proof(folder,require_signed=True)["authenticated"]
    (folder/"unlisted.log").write_bytes(b"added")
    assert not verify_proof(folder)["valid"]
    (folder/"unlisted.log").unlink()
    current["files"]["incident.json"] = "0"*64
    path = folder/"proof-manifest.json"
    path.write_bytes(signing.canonical(current))
    assert not verify_proof(folder)["valid"]
    current.pop("signature")
    current["version"] = 1
    path.write_bytes(signing.canonical(current))
    assert not verify_proof(folder)["valid"]
    legacy = next((ROOT/"demo/verified-runs").glob("*/incident.json")).parent
    assert verify_proof(legacy)["valid"] and not verify_proof(legacy,require_signed=True)["valid"]


def test_one_use_approval_expiry_and_race():
    clock=[0]
    review=ReviewSessions(clock=lambda:clock[0],lifetime=2)
    digest="b"*64
    plan={"repo":"owner/app","approval_sha256":digest}
    token=review.issue("id",plan)
    def use(value):
        try:
            review.consume("id","owner/app",digest,value,digest[-8:])
            return True
        except ValueError:
            return False
    clock[0]=2
    assert not use(token)
    token=review.issue("id",plan)
    with pytest.raises(ValueError):
        review.consume("id","owner/app",digest,token,"wrong")
    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(use,[token]*4))==1


def test_operator_review_ui_ticket_is_required_and_single_use(monkeypatch):
    import importlib
    from fastapi.testclient import TestClient
    api=importlib.import_module("apps.public-api.main")
    digest="c"*64
    plan={"repo":"org/project","approval_sha256":digest}
    incident={"id":"abcdef012345"}
    monkeypatch.setattr(api.orchestrator,"plan_incident_pr",Mock(return_value=(plan,incident)))
    publish=Mock(return_value=({"status":"DRAFT_PR_CREATED"},incident))
    monkeypatch.setattr(api.orchestrator,"publish_incident_pr",publish)
    with TestClient(api.app, headers={"Authorization":"Bearer "+api.TOKEN}) as client:
        url="/v1/incidents/abcdef012345/pr"
        packet=client.post(url+"/plan",json={"repo":plan["repo"]}).json()
        body={"repo":plan["repo"],"approve_sha256":digest,"allow_external":True}
        assert client.post(url,json=body).status_code==400
        body.update(review_token=packet["review_token"],confirmation=digest[-8:])
        assert client.post(url,json={**body,"repo":"org/other"}).status_code==400
        publish.assert_not_called()
        assert client.post(url,json=body).status_code==200
        assert client.post(url,json=body).status_code==400
        publish.assert_called_once()
