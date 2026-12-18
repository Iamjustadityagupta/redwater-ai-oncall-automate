"""Fresh loopback failures with checked outcomes, raw samples and per-run metrics."""
import argparse
from datetime import datetime, timezone
from html import escape
import json
import os
from pathlib import Path
import sys

from evaluation.cross_repo import measure
from oncall import orchestrator as orch
from oncall.proof import verify_proof


def assess(run, root, expected):
    status = run["status"]
    tests = run.get("after_tests", {})
    replay = run.get("replay", {})
    gate = run.get("recovery_proof", {})
    restored = (run.get("rollback") or {}).get("correct_responses", 0)
    verified = verify_proof(root, require_signed=True)
    stages = [e["stage"] for e in run["timeline"]]
    passed = (status == expected and verified["valid"] and "DETECTED" in stages
              and tests.get("baseline") == {"exit_code": 1, "contract_marker": True}
              and run["sponsor_receipts"]["github"]["status"] == "SKIPPED_NO_REPO")
    if expected == "ESCALATED":
        passed &= (tests.get("status") == "CONTRACT_FAILED" and tests.get("passed") is False
                   and not replay and "CANARY_STARTED" not in stages and "RESOLVED" not in stages)
    else:
        proof = orch.recalculate(root)
        decision = "PASS" if expected == "RESOLVED" else "FAIL"
        passed &= (proof["valid"] and proof["decision"] == decision and replay.get("passed") is True
                   and gate.get("decision") == decision and run["reference_proof"]["passed"] is True)
        if expected == "ROLLED_BACK":
            passed &= restored == 10 and "RESOLVED" not in stages
    return {"incident": run["id"], "scenario": run["scenario_id"], "expected": expected,
            "status": status, "passed": bool(passed), "signed": verified["authenticated"],
            "contract": tests.get("status"), "replayed": replay.get("requests", 0),
            "before": replay.get("before"), "after": replay.get("after"),
            "canary_ms": run.get("recovery", {}).get("p95_latency_ms"),
            "budget_ms": run.get("latency_budget_ms"), "restored": restored,
            "diagnosis": run.get("diagnosis", {}).get("grade",{}).get("verdict"),
            "seconds":run["elapsed_seconds"]}


def describe(data):
    lines = ["## AEGIS recovery drills", "", f"Run at {data['time']} UTC · {data['revision']}", "",
             "| Injected scenario | Expected | Observed | Replayed | Canary p95 (ms) | Restored | Valid |",
             "|---|---|---|---:|---:|---:|---|"]
    for r in data["drills"]:
        lines.append(f"| {r['scenario']} | {r['expected']} | {r['status']} | {r['replayed']} | "
                     f"{r.get('canary_ms') or '—'} | {r['restored']} | {'PASS' if r['passed'] else 'FAIL'} |")
    lines.extend(["", f"OSS module mutations passed: {sum(x['passed'] for x in data['oss'])}/5.",
                  "Synthetic HTTP and AST checks only. Statement coverage is measured in a separate job.", ""])
    return "\n".join(lines)


def dashboard(data):
    drills = data["drills"]
    ok = sum(r["passed"] for r in drills)
    total = sum(r["replayed"] for r in drills)
    restored = sum(r["restored"] for r in drills)
    cards = []
    for r in drills:
        ms, limit = r.get("canary_ms"), r.get("budget_ms")
        before, after = r.get("before"), r.get("after")
        label = f"{ms:.1f} / {limit:g} ms" if ms is not None else "Stopped before canary"
        ratio = min(100, 100*ms/limit) if ms is not None else 0
        case = escape(r["scenario"].replace("-", " ").capitalize())
        route = f"{r['replayed']} requests · {before['failed']} → {after['failed']} incorrect" if before and after else "No replay"
        cards.append(f"""<tr><td><strong>{case}</strong><small>{escape(r['incident'])}</small></td>
        <td>{escape(r['status'])}<small>Expected {escape(r['expected'])}</small></td>
        <td>{route}<small>Diagnosis · {escape(str(r.get('diagnosis') or 'unavailable'))}</small></td>
        <td>{label}<div class="bar"><i class="{'slow' if ms and ms > limit else ''}" style="width:{ratio:.2f}%"></i></div></td>
        <td class="{'ok' if r['passed'] else 'bad'}">{'PASS' if r['passed'] else 'FAIL'}<small>{'HMAC verified' if r.get('signed') else 'Unverified'}</small></td></tr>""")
    modules = "".join(f"<tr><td>{escape(r['repo'])}</td><td>{escape(r['version'])}</td>"
                      f"<td><code>{escape(r['mutation'])}</code></td><td><code>{escape(r['repair'])}</code></td>"
                      f"<td class='{'ok' if r['passed'] else 'bad'}'>{'PASS' if r['passed'] else 'FAIL'}</td></tr>" for r in data["oss"])
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AEGIS · Fault injection</title><style>
*{box-sizing:border-box}body{margin:0;background:#f3f5f6;color:#102731;font:15px/1.45 system-ui,sans-serif}
main{max-width:1240px;margin:auto;padding:42px 4%}header{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
header b{background:#153640;color:white;padding:6px 12px;border-radius:5px;letter-spacing:2px;font-size:12px}
h1{font-size:clamp(34px,4vw,54px);line-height:1.1;letter-spacing:-.045em;margin:30px 0 8px}p,small{color:#506670}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:1px;background:#35505b;margin:32px 0;border-radius:12px;overflow:hidden}
.stats div{padding:22px;background:#10323d;color:#cbedeb}.stats b{display:block;font-size:36px;color:white;letter-spacing:-.04em}
h2{font-size:22px;letter-spacing:-.03em;margin:30px 0 12px}.wrap{overflow:auto;border-radius:10px;border:1px solid #dbe2e5}
table{width:100%;border-collapse:collapse;white-space:nowrap;background:white;font-size:14px}
td,th{text-align:left;border-bottom:1px solid #e1e8eb;padding:15px}th{font-size:12px;color:#38505a;background:#e7edef}
small{display:block;margin-top:4px;font-size:12px;font-weight:400}.ok,.bad{font-weight:bold;color:#086855}.bad{color:#af370d}
.bar{height:5px;margin-top:10px;background:#e3edee;border-radius:5px;overflow:hidden}i{display:block;height:100%;background:#0f9c82;min-width:0}i.slow{background:#dc672d}
footer{margin-top:26px;border-top:1px solid #bccdd1;padding-top:16px;color:#506670}a{color:#165667}
</style><main>""" + f"""<header><b>AEGIS Ω</b> <span>Recovery engineering / Fault injection</span></header>
<h1>Did the recovery gates hold?</h1><p>{escape(data['time'])} UTC · {escape(data['revision'])} · Local HTTP with synthetic requests</p>
<div class="stats"><div><b>{ok} / {len(drills)}</b>Expected outcomes</div><div><b>{total}</b>Replayed requests</div>
<div><b>{restored}</b>Restoration checks passed</div><div><b>{sum(r['passed'] for r in data['oss'])} / 5</b>Module ASTs restored</div></div>
<h2>Incident results</h2><p>A correct rollback or an early contract block counts as a passing drill. Orange marks latency above budget.</p>
<div class="wrap"><table><thead><tr><th>Injected fault</th><th>Outcome</th><th>HTTP replay</th><th>Canary p95 / budget</th><th>Check</th></tr></thead>
<tbody>{''.join(cards)}</tbody></table></div>
<h2>Optional field mutations</h2><p>One expression per source module. Seven held-out inputs per expression and a whole-module AST comparison.</p>
<div class="wrap"><table><thead><tr><th>Project</th><th>Version</th><th>Injected fault</th><th>Derived repair</th><th>Check</th></tr></thead>
<tbody>{modules}</tbody></table></div><footer>Snapshot generated by <code>python -m evaluation.chaos</code>. HMAC verification ran on the originating host.
The figures exclude statement coverage, upstream suites and external service availability. <a href="metrics.json">Raw metrics</a></footer></main></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("runs/chaos"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = {"time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            "revision":os.getenv("GITHUB_SHA","local workspace")[:16], "drills":[], "oss":measure()}
    cases = [(name,"RESOLVED",{}) for name in sorted(orch.safe_runner.PINS) if name != "legacy"]
    cases.extend([("division-zero-crash","ESCALATED",{"simulate_bad_patch":True}),
                  ("null-pointer-deploy","ROLLED_BACK",{"simulate_rollback":True})])
    for scenario, expected, kwargs in cases:
        try:
            run, root = orch.run_incident(scenario,args.output/"runs",sandbox="local", **kwargs)
            result = assess(run,root,expected)
            if not result["passed"]:
                print(run.get("error","Unexpected outcome"), file=sys.stderr)
        except Exception as exc:
            result = dict(scenario=scenario, expected=expected, status="ERROR", passed=False,
                          incident=type(exc).__name__, replayed=0, restored=0)
        print(scenario, expected, result["status"], result["passed"], flush=True)
        data["drills"].append(result)
        (args.output/"metrics.json").write_text(json.dumps(data,indent=2),encoding="utf8")
        (args.output/"index.html").write_text(dashboard(data),encoding="utf8")
    summary = describe(data)
    (args.output/"summary.md").write_text(summary,encoding="utf8")
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf8") as target:
            target.write(summary)
    return int(not all(row["passed"] for row in data["drills"] + data["oss"]))


if __name__ == "__main__":
    sys.exit(main())
