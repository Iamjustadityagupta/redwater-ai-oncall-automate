"""Generate the read-only dashboard snapshot from verified, bundled fixtures only."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evaluation.replay import verify

OUTPUT = ROOT / "apps/command-center/app/recordings.json"


def snapshot():
    fields = ("id", "scenario_id", "scenario_title", "service", "status", "elapsed_seconds",
              "replay", "baseline", "alert_windows", "recovery", "rollback", "latency_budget_ms",
              "canary", "recovery_proof", "reference_proof", "provider", "timeline")
    results = []
    for run in verify(ROOT / "demo/verified-runs"):
        record = {key: run[key] for key in fields if key in run}
        record["repair"] = {key: run["repair"][key] for key in ("derivation", "diff", "patch_provider", "model_generated", "candidate_sha256", "approval_sha256", "kind")}
        record["diagnosis"] = {key: run["diagnosis"][key] for key in
                               ("grade", "suspected_cause", "next_check", "mode", "proposed_fix")}
        record["diagnosis"]["assessment"] = "Recorded request analysis"
        record["after_tests"] = {"passed": run["after_tests"]["passed"], "status": run["after_tests"]["status"], "runner": run["after_tests"]["runner"]}
        record["proof_integrity"] = {"valid": True, "meaning": "Unsigned recording checked when the snapshot was built."}
        record["proof_recomputed"] = {"valid": True, "decision": run["recovery_proof"]["decision"]}
        results.append(record)
    return results


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(snapshot(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
