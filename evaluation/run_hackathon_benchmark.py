"""Phase 4 benchmark runner across all 6 seeded scenarios plus rollback safety drill."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from oncall.orchestrator import run_benchmark


def format_markdown(summary):
    lines = [
        "# AEGIS Phase 4 Incident Benchmark",
        "",
        f"- **Generated at:** {summary['generated_at']}",
        f"- **Provider / Sandbox:** `{summary['provider']}` / `{summary['sandbox']}`",
        f"- **Diagnosis accuracy:** {summary['diagnosed_correctly']}/{summary['total_incidents']} ({summary['diagnosis_accuracy_pct']}%)",
        f"- **Fix contract pass rate:** {summary['fixed_with_passing_tests']}/{summary['total_incidents']} ({summary['fix_pass_rate_pct']}%)",
        f"- **End-to-end resolved:** {summary['resolved_end_to_end']}/{summary['total_incidents']}",
        f"- **Mean resolution time (MTTR):** {summary['mean_resolution_seconds']}s vs. {summary['assumed_human_baseline_mean_seconds']}s assumed human baseline ({summary['speedup_vs_assumed_human_baseline']}x faster)",
        f"- **Rollback safety drill:** `{summary['rollback_safety_drill']['status']}` (rolled_back_cleanly={summary['rollback_safety_drill']['rolled_back_cleanly']})",
        "",
        "| Scenario | Category | Service | Status | Contract | Proof Valid | Time (s) | Human Baseline (s) |",
        "|---|---|---|---|---|---|---:|---:|",
    ]
    for row in summary["runs"]:
        lines.append(
            f"| {row['scenario_id']} | {row['category']} | {row['service']} | {row['status']} | "
            f"{'PASS' if row['contract_passed'] else 'FAIL'} | {'PASS' if row['proof_valid'] else 'FAIL'} | "
            f"{row['elapsed_seconds']} | {row['assumed_human_baseline_seconds']} |"
        )
    lines.append("")
    lines.append(f"> {summary['note']}")
    return "\n".join(lines) + "\n"


def main():
    out = ROOT / "runs"
    summary = run_benchmark(output=out, provider="offline", sandbox="auto")
    (out / "benchmark-latest.md").write_text(format_markdown(summary), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0 if summary["resolved_end_to_end"] == summary["total_incidents"] and summary["rollback_safety_drill"]["rolled_back_cleanly"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
