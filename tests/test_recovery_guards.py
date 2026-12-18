"""Regression tests for the six findings from the project review."""
import ast
import json
import shutil
from unittest.mock import Mock

import pytest

from oncall import diagnosis_grade, github_review, orchestrator, replay_gate, safe_runner
from oncall.proof import seal
from oncall.repair_rules import synthesize

CATALOG = orchestrator.CATALOG_DIR
NAMES = sorted(p.parent.name for p in CATALOG.glob("*/scenario.json"))
BUNDLES = CATALOG.parents[1] / "verified-runs"


def bundle(status):
    for record in sorted(BUNDLES.glob("*/incident.json")):
        incident = json.loads(record.read_text("utf8"))
        if incident["status"] == status and incident["scenario_id"] == "null-pointer-deploy":
            return record.parent, incident
    raise AssertionError("Missing portable recording")


@pytest.mark.parametrize("name", NAMES)
def test_repair_needs_no_solution_file(tmp_path, name):
    # Build a source-only tree with no reference, label, ID, description or scenario metadata.
    path = CATALOG / name
    shutil.copytree(path / "broken", tmp_path / "broken")
    shutil.copyfile(path / "contract.py", tmp_path / "contract.py")
    proposal = tmp_path / "proposed"
    manifest = orchestrator._prepare_proposal({"folder": tmp_path}, proposal)
    actual = (proposal / "candidate/app.py").read_bytes()
    original = (path / "broken/app.py").read_text("utf8")
    assert actual != (path / "healthy/app.py").read_bytes()
    assert actual == synthesize(original)[0].encode()
    assert manifest["derivation"]["origin"] == "broken-source-ast"
    assert "broken-v1" in actual.decode()
    with pytest.raises(ValueError):
        synthesize(actual.decode())


@pytest.mark.parametrize("name", NAMES)
def test_unseen_names_and_line_offsets(name):
    original = (CATALOG / name / "broken/app.py").read_text("utf8")
    tree = ast.parse(original)
    # Strip comments and reformat. Rename locals without changing field names.
    rename = {"quantity", "item", "tax_bps", "total", "orders", "line", "amt", "avg", "sku", "matched",
              "row", "_CACHE", "MAX_CACHE_ENTRIES", "CATALOG_ROWS"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in rename:
            node.id = "new_" + node.id
    source = "# instrumentation retained\n\n" + ast.unparse(tree) + "\n"
    fixed, rule = synthesize(source)
    assert fixed.startswith("# instrumentation retained\n\n")
    assert rule["start_line"] > 2
    assert "new_" in fixed and source != fixed
    # The interpreter applies the new syntax to an independent request.
    state = {"new__CACHE": [], "new_MAX_CACHE_ENTRIES": 3,
             "new_CATALOG_ROWS": [{"sku": "item", "price_cents": 57}]}
    machine = safe_runner.Process(fixed.encode(), {})
    machine.shared = state
    payload, expected = {
        "null-pointer-deploy": ({"items": [{"unit_price_cents": 91}]}, {"total_cents": 91, "currency": "INR"}),
        "division-zero-crash": ({"orders_cents": []}, {"count": 0, "total_cents": 0, "avg_cents": 0}),
        "wrong-env-config": ({"subtotal_cents": 777}, {"subtotal_cents": 777, "tax_cents": 62, "total_cents": 839}),
        "bad-dependency-schema": ({"lines": [{"amount": 9}, {"amount": {"cents": 87}}]}, {"sum_cents": 96}),
        "slow-query-regression": ({"skus": ["item", "unknown", "item"]}, {"count": 2, "prices_cents": [57, 57]}),
        "memory-cache-leak": ({"session_id": "new"}, {"cached": True, "cache_size": 3}),
    }[name]
    if name == "memory-cache-leak":
        for i in range(3):
            machine({"session_id": str(i)})
    assert machine(payload) == expected
    if name == "memory-cache-leak":
        assert [item["session_id"] for item in state["new__CACHE"]] == ["1", "2", "new"]


def test_ambiguous_and_unknown_sources_require_review():
    sample = "    count = item['quantity']\n    if type(count) is not int or count < 1:\n        raise ValueError('invalid')\n"
    with pytest.raises(ValueError, match="found 2"):
        synthesize("def process(item):\n" + sample + sample)
    with pytest.raises(ValueError, match="found 0"):
        synthesize("def process(item):\n    return item\n")


@pytest.mark.parametrize(("cause", "refs", "expected"), [
    ("KeyError from a missing quantity", ["OBS"], "matched"),
    ("Division by zero in the empty order batch", ["OBS"], "incorrect"),
    ("The missing quantity was ruled out", ["OBS"], "abstained"),
    ("A missing quantity or an empty batch causing division by zero", ["OBS"], "abstained"),
    ("Missing quantity", ["nonexistent"], "uncited"),
    ("Network error", ["OBS"], "abstained"),
])
def test_grader_ignores_claimed_success_and_fix_text(cause, refs, expected):
    grade = diagnosis_grade.grade({"suspected_cause": cause, "evidence_ids": refs, "diagnosed_correctly": True,
                                   "proposed_fix": "Default missing quantity"}, [{"id": "OBS"}], "null-pointer-deploy")
    assert grade["verdict"] == expected
    assert grade["correct"] is (expected == "matched")


@pytest.mark.parametrize("mutation", ["delete", "empty", "drop", "reorder", "typed", "candidate",
                                     "receipt", "grade", "no_keploy", "no_confirmation", "tamper_reference"])
def test_reseal_does_not_bypass_semantic_recheck(tmp_path, mutation):
    original, run = bundle("RESOLVED")
    root = tmp_path / original.name
    shutil.copytree(original, root)
    trace_path = root / replay_gate.TRACE
    trace = json.loads(trace_path.read_bytes())
    if mutation == "delete":
        trace_path.unlink()
    elif mutation == "empty":
        trace["after"] = []
    elif mutation == "drop":
        trace["before"].pop()
    elif mutation == "reorder":
        trace["after"].reverse()
    elif mutation == "typed":
        trace["after"][0]["body"]["total_cents"] = 250.0
    elif mutation == "candidate":
        (root / "candidate/app.py").write_text("this is different")
    elif mutation == "receipt":
        run["replay"]["candidate_sha256"] = "0" * 64
    elif mutation == "grade":
        run["diagnosis"]["suspected_cause"] = "Tax string parsing"
    elif mutation == "no_keploy":
        run["keploy_required"] = True
    elif mutation == "no_confirmation":
        run["after_tests"]["passed"] = False
    elif mutation == "tamper_reference":
        run["reference_proof"]["passed"] = False
    if trace_path.exists():
        trace_path.write_bytes(replay_gate.canonical(trace))
        run["replay"]["trace_sha256"] = replay_gate.digest(trace)
    (root / "incident.json").write_text(json.dumps(run))
    seal(root)
    assert orchestrator.verify_proof(root)["valid"]
    assert not orchestrator.recalculate(root)["valid"]


def test_missing_replay_never_starts_canary_or_pr(tmp_path, monkeypatch):
    canary = Mock(side_effect=AssertionError("Canary ran"))
    monkeypatch.setattr(orchestrator, "_canary", canary)
    monkeypatch.setattr(replay_gate, "execute", lambda *args: [])
    run, _ = orchestrator.run_incident("null-pointer-deploy", tmp_path, sandbox="local", repo="owner/repo")
    assert run["after_tests"]["passed"] and run["status"] == "ESCALATED"
    assert "Replay" in run["error"]
    assert not any(e["stage"] in ("RESOLVED", "PR_STAGE") for e in run["timeline"])
    canary.assert_not_called()


def test_replay_without_original_fault_rejected():
    root, run = bundle("RESOLVED")
    trace = json.loads((root / replay_gate.TRACE).read_bytes())
    trace["before"] = trace["after"]
    with pytest.raises(ValueError, match="original regression"):
        replay_gate.assess(trace, run)


@pytest.mark.parametrize("status", ["ROLLED_BACK", "RESOLVED"])
def test_publishing_without_all_gates_cannot_make_network_call(status):
    original, run = bundle(status)
    network = Mock()
    with pytest.raises(ValueError):
        orchestrator.publish_incident_pr(original.name, "owner/repo", "digest", allow_external=True,
                                         runs_dir=BUNDLES, request=network)
    with pytest.raises(ValueError):
        github_review.publish_generic(original / "proposal", "owner/repo", "app.py", "unused",
                                      scenario_id=run["scenario_id"], allow_external=True, request=network)
    network.assert_not_called()


def test_runner_rejects_edit_outside_policy_before_start(tmp_path, monkeypatch):
    candidate = tmp_path / "app.py"
    source = (CATALOG / "null-pointer-deploy/broken/app.py").read_text()
    repaired = synthesize(source)[0]
    candidate.write_text(repaired + "\nprint('not approved')\n")
    popen = Mock()
    monkeypatch.setattr(orchestrator.subprocess, "Popen", popen)
    with pytest.raises(PermissionError):
        orchestrator.LocalHttpService(candidate, tmp_path / "log", "patched-staging")
    popen.assert_not_called()
    candidate.write_text(repaired)
    argv = safe_runner.command(candidate)
    assert argv[4].endswith("safe_runner.py") and argv[4] != str(candidate)
    contract = tmp_path / "contract.py"
    contract.write_text("print('untrusted contract')")
    with pytest.raises(PermissionError, match="contract"):
        safe_runner.command(candidate, contract=contract)


def test_failure_drill_cannot_be_promoted_as_a_fix():
    original = (CATALOG / "wrong-env-config/broken/app.py").read_text()
    with pytest.raises(PermissionError):
        safe_runner.check((original + safe_runner.DRILL).encode(), original)


def test_cli_success_without_traffic_cannot_authorize_recovery(tmp_path, monkeypatch):
    monkeypatch.setattr(orchestrator.hd, "keploy_replay",
                        lambda *a, **kw: {"status": "CLI_EXIT_ZERO", "exit_code": 0})
    run, _ = orchestrator.run_incident("wrong-env-config", tmp_path, keploy_command="candidate", sandbox="local")
    assert run["replay"]["passed"]
    assert run["sponsor_receipts"]["keploy"]["status"] == "CLI_FAILED"
    assert run["status"] == "ESCALATED" and not run.get("canary")


def test_replay_logs_and_approval_cannot_be_reused_after_mutation(tmp_path, replay_transport):
    run, root = orchestrator.run_incident("null-pointer-deploy", tmp_path, repo="owner/repo",
                                          sandbox="local", keploy_command="candidate")
    assert run["status"] == "RESOLVED", run.get("error")
    stages = [event["stage"] for event in run["timeline"]]
    assert stages.index("REPLAY_PASSED") < stages.index("CANARY_STARTED") < stages.index("RESOLVED") < stages.index("PR_STAGE")
    receipt = run["sponsor_receipts"]
    assert receipt["keploy"]["http_requests"] == 20
    network = Mock()
    log = root / "keploy-service.jsonl"
    log.write_bytes(b"")
    seal(root)
    with pytest.raises(ValueError):
        orchestrator.publish_incident_pr(run["id"], "owner/repo", receipt["github"]["approval_sha256"],
                                         allow_external=True, runs_dir=tmp_path, request=network, sandbox="local")
    network.assert_not_called()
