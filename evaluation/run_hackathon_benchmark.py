"""Local benchmark runner across all 6 seeded scenarios plus rollback safety drill."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from oncall.orchestrator import benchmark_passed, run_benchmark


def format_markdown(summary):
    mean = summary["mean_resolution_seconds"]
    timing = f"{mean}s" if mean is not None else "no verified recoveries"
    lines = [
        "# AEGIS Incident Benchmark",
        "",
        f"- **Generated at:** {summary['generated_at']}",
        f"- **Provider / Sandbox:** `{summary['provider']}` / `{summary['sandbox']}`",
        f"- Cited diagnosis matches {summary['diagnosed_correctly']}/{summary['total_incidents']}. Missing answers earn zero.",
        f"- Successful HTTP replays {summary['replays_passed']}/{summary['total_incidents']}",
        f"- **Fix contract pass rate:** {summary['fixed_with_passing_tests']}/{summary['total_incidents']} ({summary['fix_pass_rate_pct']}%)",
        f"- **End-to-end resolved:** {summary['resolved_end_to_end']}/{summary['total_incidents']}",
        f"- Mean time across verified recoveries only — {timing}",
        f"- **Rollback safety drill:** `{summary['rollback_safety_drill']['status']}` (rolled_back_cleanly={summary['rollback_safety_drill']['rolled_back_cleanly']})",
        "",
        "| Scenario | Category | Service | Status | Contract | Proof Valid | Time (s) | Diagnosis | HTTP replay |",
        "|---|---|---|---|---|---|---:|---|---|",
    ]
    for row in summary["runs"]:
        lines.append(
            f"| {row['scenario_id']} | {row['category']} | {row['service']} | {row['status']} | "
            f"{'PASS' if row['contract_passed'] else 'FAIL'} | {'PASS' if row['proof_valid'] else 'FAIL'} | "
            f"{row['elapsed_seconds']} | {row['grade'].get('verdict', 'missing')} | {'PASS' if row['replayed'] else 'BLOCKED'} |"
        )
    lines.append("")
    lines.append(f"> {summary['note']}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=("offline","ollama"), default="offline")
    args = parser.parse_args()
    out = ROOT / "runs"
    summary = run_benchmark(output=out, provider=args.provider, sandbox="auto")
    (out / "benchmark-latest.md").write_text(format_markdown(summary), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0 if benchmark_passed(summary) else 2


if __name__ == "__main__":
    raise SystemExit(main())
