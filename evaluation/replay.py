"""Recheck packaged local measurements with the standard library only."""
from html import escape
import json
from pathlib import Path
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from packages.domain_loader import domain

recalculate = domain("domains.09-verification.evidence-integrity.recompute").recalculate


def verify(root):
    scenarios = {p.parent.name for p in (ROOT / "demo/fault-injection/catalog").glob("*/scenario.json")}
    resolved, rollbacks, runs = set(), [], []
    for folder in sorted(root.iterdir()):
        if not folder.is_dir() or folder.name.startswith((".", "_")):
            continue
        proof = recalculate(folder)
        if not proof["valid"]:
            raise ValueError(f"{folder.name} failed verification. {proof.get('reason')}")
        run = json.loads((folder / "incident.json").read_text(encoding="utf-8"))
        scenario = run["scenario_id"]
        if scenario not in scenarios or run["id"] != folder.name:
            raise ValueError("Unrecognized scenario or mismatched incident ID")
        source = ROOT / "demo/fault-injection/catalog" / scenario
        policy = json.loads((source / "scenario.json").read_text(encoding="utf-8"))
        if run["latency_budget_ms"] != policy["latency_budget_ms"]:
            raise ValueError("Scenario policy mismatch")
        if (folder / "candidate/app.py").read_text(encoding="utf-8") != (source / "healthy/app.py").read_text(encoding="utf-8"):
            raise ValueError("Fixture mismatch")
        if run["status"] == "RESOLVED" and proof["decision"] == "PASS":
            resolved.add(scenario)
        elif run["status"] == "ROLLED_BACK" and proof["decision"] == "FAIL":
            rollbacks.append(scenario)
        else:
            raise ValueError("Unexpected recovery state")
        runs.append(run)
    if resolved != scenarios or rollbacks != ["null-pointer-deploy"] or len(runs) != 7:
        raise ValueError("Expected six distinct recoveries and a checkout rollback")
    return sorted(runs, key=lambda r: (r["status"], r["scenario_id"]))


def report(runs):
    seconds = mean(r["elapsed_seconds"] for r in runs if r["status"] == "RESOLVED")
    cards = []
    for r in runs:
        c, ref = r["canary"]["candidate"], r["canary"]["reference"]
        failed = r["status"] == "ROLLED_BACK"
        outcome = "Rolled back" if failed else "Resolved"
        recovery = (f"Restoration passed {r['rollback']['correct_responses']}/10 probes at "
                    f"{r['rollback']['p95_latency_ms']:.1f} ms p95." if failed else "All candidate gates passed.")
        cards.append(f"""
        <details class="{'rollback' if failed else 'pass'}">
          <summary><span>{escape(r['scenario_title'])}<small>{escape(r['service'])} / {escape(r['id'])}</small></span>
          <span>{c['p95_latency_ms']:.1f} ms<small>Candidate p95</small></span>
          <span>{r['elapsed_seconds']:.1f} s<small>Run time</small></span><b>{outcome}</b></summary>
          <article><h3>{recovery}</h3>
          <p>Candidate {c['correct_responses']}/{c['requests']} correct. Reference {ref['correct_responses']}/{ref['requests']} correct at {ref['p95_latency_ms']:.1f} ms p95.
          Base latency budget {r['latency_budget_ms']:.0f} ms. Candidate limit {escape(r['recovery_proof']['gates'][-1]['required'])}.</p>
          <p>{escape(r['diagnosis']['suspected_cause'])}</p>
          <pre>{escape(r['repair']['diff'])}</pre></article>
        </details>""")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>AEGIS | Recovery evidence</title>
    <style>
    *{{box-sizing:border-box}}body{{background:#0f0f0f;color:#ececec;font:16px/1.5 system-ui;margin:0}}
    main{{max-width:1100px;margin:auto;padding:5vw 4vw}}h1{{font-size:clamp(30px,5vw,54px);line-height:1.1;letter-spacing:-.04em;margin:20px 0}}
    p,small{{color:#b6b6b6}}small{{display:block;font-size:13px;margin-top:5px}}header,b,h3{{color:#34d399}}
    header{{font:600 13px monospace;letter-spacing:2px}}details{{border-top:1px solid #3f3f3f}}
    summary{{display:grid;grid-template-columns:2.6fr 1fr 1fr 1fr;gap:14px;cursor:pointer;padding:20px 12px;align-items:center}}
    summary:hover,details[open]{{background:#212121}}summary b:after{{content:' +'}}details[open] b:after{{content:' −'}}
    .rollback b{{color:#fbbf24}}article{{padding:1px 18px 12px}}pre{{background:#171717;padding:16px;overflow:auto;color:#ececec}}
    footer{{border-top:1px solid #3f3f3f;padding-top:18px;color:#b6b6b6;font-size:14px}}
    @media(max-width:700px){{summary{{grid-template-columns:1fr 1fr}}summary span:first-child{{grid-column:1/-1}}}}
    </style><main><header>AEGIS / OFFLINE REHEARSAL</header>
    <h1>Six recoveries and one rollback</h1>
    <p>Mean local recovery time <strong>{seconds:.2f} s</strong> across six synthetic incidents. The rollback drill is timed separately.
    Expand a run to inspect its patch and probe results.</p>
    {''.join(cards)}
    <footer>Recorded on {escape(runs[0]['started_at'][:10])} UTC. Known fixture repairs, no live AI calls.
    Run <code>python evaluation/replay.py</code> to check the saved measurements again.
    The manifests are unsigned. This replay does not rerun services or measure production reliability.</footer></main></html>"""


if __name__ == "__main__":
    runs = verify(ROOT / "demo/verified-runs")
    for run in runs:
        print(run["scenario_id"], run["status"], run["elapsed_seconds"], "s")
    (ROOT / "DEMO.html").write_text(report(runs), encoding="utf-8")
    print("7 verified records. Open DEMO.html")
