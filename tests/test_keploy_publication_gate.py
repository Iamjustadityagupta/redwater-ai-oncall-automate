"""Fail-closed orchestrator publication gate; no real external requests."""
from unittest.mock import patch

import pytest
from oncall import orchestrator as orch


@pytest.mark.parametrize("receipt", [None, {}, {"status": "CLI_FAILED", "exit_code": 1},
    {"status": "SKIPPED_NOT_CONFIGURED"}, {"status": "SKIPPED_NO_APP_COMMAND"},
    {"status": "CLI_EXIT_ZERO", "exit_code": False, "proposal_sha256": "digest"},
    {"status": "CLI_EXIT_ZERO", "exit_code": 0, "proposal_sha256": "other"},
    {"status": "CLI_EXIT_ZERO", "exit_code": 0}])
def test_gate_rejects_unverified_receipts(receipt):
    incident = {"after_tests": {"passed": True}, "sponsor_receipts": {"keploy": receipt}}
    assert not orch._keploy_publication_allowed(incident, "digest")


def test_gate_requires_contract_and_keploy():
    receipt = {"status": "CLI_EXIT_ZERO", "exit_code": 0, "proposal_sha256": "digest"}
    incident = {"after_tests": {"passed": True}, "sponsor_receipts": {"keploy": receipt}}
    assert not orch._keploy_publication_allowed(incident, "digest")
    incident["repair"] = {"candidate_sha256": "a" * 64}
    receipt.update(scope="generated-candidate", candidate_sha256="b" * 64)
    assert not orch._keploy_publication_allowed(incident, "digest")
    receipt["candidate_sha256"] = "a" * 64
    assert not orch._keploy_publication_allowed(incident, "digest")
    receipt.update(http_requests=20, log_sha256="a"*64, suite_sha256="b"*64)
    assert orch._keploy_publication_allowed(incident, "digest")
    incident["after_tests"]["passed"] = False
    assert not orch._keploy_publication_allowed(incident, "digest")


def test_delayed_publication_cannot_bypass_keploy(tmp_path):
    proposal = tmp_path / "proposal"
    proposal.mkdir()
    (proposal / "proposal.json").write_text('{"approval_sha256":"digest"}')
    (tmp_path / "verification-contract.py").write_text('# contract')
    incident = {"after_tests": {"passed": True}, "sponsor_receipts": {"keploy": {"status": "CLI_FAILED"}}}
    with patch.object(orch, "_load_run_folder", return_value=(tmp_path, incident)), \
         patch.object(orch.github_review, "publish_generic") as publish:
        with pytest.raises(ValueError, match="Keploy replay required"):
            orch.publish_incident_pr("abc", "owner/repo", "approval", allow_external=True)
        publish.assert_not_called()


def test_inline_publication_blocks_failed_keploy(tmp_path):
    with patch.object(orch.hd, "keploy_replay", return_value={"status": "CLI_FAILED", "exit_code": 1}), \
         patch.object(orch.github_review, "publish_generic") as publish:
        incident, _ = orch.run_incident("null-pointer-deploy", output=tmp_path, sandbox="local",
            repo="owner/repo", approve_pr=True, allow_external=True, keploy_command="mocked")
        assert incident["after_tests"]["passed"] is True
        assert incident["sponsor_receipts"]["github"]["status"] == "BLOCKED_KEPLOY_REQUIRED"
        publish.assert_not_called()
