"""Negative controls for the gates in the CI chaos job."""
from evaluation.chaos import assess
from oncall import orchestrator as orch


def test_broken_contract_never_advances(tmp_path):
    run, folder = orch.run_incident("division-zero-crash", tmp_path, sandbox="local",
                                    simulate_bad_patch=True)
    assert assess(run, folder, "ESCALATED")["passed"]
    assert not assess(run, folder, "RESOLVED")["passed"]
    (folder / "repair.diff").write_bytes(b"modified")
    assert not assess(run, folder, "ESCALATED")["passed"]
