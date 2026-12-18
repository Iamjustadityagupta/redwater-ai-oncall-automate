"""Recheck packaged local measurements with the standard library only."""
from html import escape
import json
from pathlib import Path
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from packages.domain_loader import domain
from oncall.repair_rules import synthesize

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
        if (folder / "candidate/app.py").read_bytes() != synthesize((source / "broken/app.py").read_text(encoding="utf-8"))[0].encode():
            raise ValueError("Repair derivation mismatch")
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
    """Render a portable, dependency-free incident explorer from verified records."""
    good = [r for r in runs if r["status"] == "RESOLVED"]
    typical = mean(r["elapsed_seconds"] for r in good)
    graded = sum(r["diagnosis"]["grade"]["correct"] for r in good)
    requests = sum(r["replay"]["requests"] for r in good)
    cards = []
    for r in sorted(runs, key=lambda r: (r["scenario_id"] != "null-pointer-deploy", r["status"], r["service"])):
        failed = r["status"] == "ROLLED_BACK"
        tr, change = r["replay"], r["repair"]["derivation"]
        sample, reference = r["canary"]["candidate"], r["canary"]["reference"]
        label = "Rolled back" if failed else "Recovered"
        grade = r["diagnosis"]["grade"]
        status = "The candidate passed its HTTP replay and both canary windows passed."
        if failed:
            rollback = r["rollback"]
            status = (f"The replay passed. The injected delay then pushed candidate p95 above the gate. "
                      f"After rollback, {rollback['correct_responses']} of {rollback['requests']} restoration probes passed.")
        diff = "\n".join(f'<span class="{"plus" if line.startswith("+") else "minus" if line.startswith("-") else ""}">{escape(line)}</span>'
                         for line in r["repair"]["diff"].splitlines())
        cards.append(f"""<details class="case {'fail' if failed else 'pass'}" {'open' if not cards else ''}>
        <summary>
          <span><b>{escape(r['service'].title())}{' · delay drill' if failed else ''}</b><small>{escape(r["scenario_title"])}</small></span>
          <span>{tr['requests']}<small>Replayed</small></span>
          <span>{sample['p95_latency_ms']:.2f} ms<small>Canary p95</small></span>
          <em>{label}</em>
        </summary>
        <article>
          <div class="columns">
          <section><h3>01 / Diagnosis</h3><p>{escape(r["diagnosis"]["suspected_cause"])}</p>
          <small>Rubric · {escape(grade["verdict"])} · {escape(grade["expected"].replace('_',' '))}</small></section>
          <section><h3>02 / Source rewrite</h3><p>{escape(change['reason'])}</p><small>app.py · line {change['start_line']} · contract failed before and passed after</small></section>
          </div>
          <div class="columns">
          <section><h3>03 / Request replay</h3>
          <p>Incorrect responses <strong>{tr["before"]["failed"]} → {tr["after"]["failed"]}</strong></p>
          <p>p95 <strong>{tr["before"]["p95_ms"]:.2f} → {tr["after"]["p95_ms"]:.2f} ms</strong></p>
          <small>Same ordered inputs · {r["latency_budget_ms"]:.0f} ms replay budget</small></section>
          <section><h3>04 / Canary</h3><p>{status}</p><small>{sample["requests"]} candidate probes · {reference["requests"]} reference probes</small></section>
          </div>
          <details class="edit"><summary>Inspect the source diff</summary><pre>{diff}</pre></details>
          <footer><span>Run {escape(r["id"])} · {r['elapsed_seconds']:.2f} s</span>
          <a href="demo/verified-runs/{escape(r["id"])}/incident.json">Incident JSON ↗</a>
          <a href="demo/verified-runs/{escape(r["id"])}/replay-samples.json">HTTP samples ↗</a>
          <a href="demo/verified-runs/{escape(r["id"])}/proof-manifest.json">SHA-256 manifest ↗</a></footer>
        </article></details>""")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>AEGIS OMEGA · Recovery evidence</title>
    <style>
    *{{box-sizing:border-box}}body{{margin:0;background:#0b1117;color:#f1f6f8;font:16px/1.52 system-ui,sans-serif}}
    main{{margin:auto;max-width:1120px;padding:38px 30px}}header,nav,footer, .edit summary{{display:flex;flex-wrap:wrap;align-items:center;gap:16px}}
    header{{justify-content:space-between;border-bottom:1px solid #283640;padding-bottom:20px;font-weight:750;letter-spacing:.08em}}
    a,h3,header span,.plus{{color:#6beac0}}a{{font-size:14px;text-underline-offset:4px;letter-spacing:0;font-weight:500}}
    h1{{font-size:clamp(32px,5vw,56px);line-height:1.06;letter-spacing:-.048em;margin:40px 0 14px;max-width:940px}}
    p{{margin:6px 0;color:#c1ced9}}main>p{{max-width:740px}}small,footer{{color:#9cb1c1;font-size:13px}}small{{display:block;margin-top:4px}}
    .stats,.columns{{display:grid;gap:14px;grid-template-columns:repeat(4,1fr);margin:28px 0}}
    .stats div,details.case{{border:1px solid #2b3946;background:#101a24;border-radius:12px}}
    .stats div{{padding:16px 20px}}.stats strong{{font-size:30px;letter-spacing:-.045em}}.stats div:last-child strong,.fail h3{{color:#ffc783}}
    nav{{margin:28px 0 14px;gap:8px}}button{{font:inherit;font-size:14px;color:#c1d4de;background:transparent;border:1px solid #354758;cursor:pointer;padding:7px 14px;border-radius:22px}}button[aria-pressed=true]{{background:#91f1cd;color:#0b2119;border-color:#91f1cd}}
    summary{{cursor:pointer;display:grid;list-style:none;align-items:center;grid-template-columns:2.3fr .8fr 1fr auto;gap:12px;padding:20px;user-select:none}}
    summary:hover{{background:#182632}}summary::-webkit-details-marker{{display:none}}summary b{{font-size:18px}}.case{{margin:10px 0;overflow:hidden}}
    .case[open]{{border-color:#457368}}.case.fail[open]{{border-color:#785733}}article{{padding:0 20px 20px;border-top:1px solid #293a45}}
    em{{font-size:14px;font-weight:600;font-style:normal;color:#6beac0}}.fail em{{color:#ffc783}}
    summary em:after,.edit summary:after{{content:'+';margin-left:16px}}details[open]>summary em:after,.edit[open]>summary:after{{content:'−'}}
    .columns{{grid-template-columns:1fr 1fr;margin:18px 0;gap:26px}}h3{{font:600 12px ui-monospace,monospace;letter-spacing:.07em;text-transform:uppercase;margin:0 0 8px}}
    .edit summary{{justify-content:space-between;background:#192835;padding:10px 14px;font-size:14px;border-radius:6px}}pre{{background:#071018;padding:16px;overflow:auto;font-size:13px;line-height:1.6}}.minus{{color:#ffacac}}
    footer{{margin-top:14px}}footer span{{margin-right:auto}}aside{{margin:28px 0;color:#a7b8c7;font-size:14px}}code{{color:#f0f5fa;overflow-wrap:anywhere}}
    @media(max-width:720px){{main{{padding:20px 14px}}.stats,summary{{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}}.stats div,summary{{padding:13px}}.columns{{grid-template-columns:1fr;gap:16px}}article{{padding:0 14px 14px}}summary>span:first-child{{grid-column:1/-1}}summary>em{{grid-column:1/-1}}footer span{{width:100%}}}}
    </style><main><header>AEGIS <span>OMEGA</span><a style="margin-left:auto" href="docs/chaos/index.html">8 live drills</a><a href="docs/pitch-deck.html">View the pitch ↗</a></header>
    <h1>Did the fix survive real requests?</h1>
    <p>Inspect recorded local HTTP traffic from six seeded failures. Compare the source change, rerun the checks and see why a passing repair can still roll back.</p>
    <div class="stats">
    <div><strong>{len(good)} / 6</strong><small>Verified recoveries</small></div>
    <div><strong>{requests}</strong><small>Replayed requests</small></div>
    <div><strong>{graded} / {len(good)}</strong><small>Offline diagnosis matches</small></div>
    <div><strong>{len(runs)-len(good)}</strong><small>Separate rollback drill</small></div></div>
    <details class="edit"><summary>Review a change before publication</summary>
    <p>These seven recordings are read-only. Run <code>python start.py --recover</code> and open
    <strong>Approvals</strong> for a live review. The dashboard shows the patch, replay, candidate and reference p95,
    and the HMAC result together. Publishing requires a fresh Keploy run, a ten-minute review session, the last
    eight digest characters and explicit consent. A rollback blocks the draft.</p>
    <p><a href="docs/live-local-model.json">Inspect the separate Qwen repair</a> ·
    <a href="docs/chaos/index.html">Open fault-injection metrics</a></p></details>
    <nav aria-label="Filter recordings"><button data-v="case" aria-pressed="true">All runs</button>
    <button data-v="pass" aria-pressed="false">Recovered</button><button data-v="fail" aria-pressed="false">Rollback</button></nav>
    {''.join(cards)}
    <aside>Recorded on {escape(runs[0]["started_at"][:10])} UTC. The mean for six local recoveries was {typical:.3f} seconds. The rollback drill is separate.
    These runs use source edits and a fixed diagnosis rubric on known scenarios. They measure neither model accuracy nor production reliability.
    Run <code>python -S evaluation/replay.py</code> to recheck the unsigned recordings. Use <code>python evaluation/run_hackathon_benchmark.py</code> to start fresh services.</aside>
    </main><script>
    for(const b of document.querySelectorAll('nav button')) b.onclick=()=>{{
      for(const m of document.querySelectorAll('nav button')) m.setAttribute('aria-pressed',String(b===m));
      for(const d of document.querySelectorAll('details.case')) d.hidden=!d.classList.contains(b.dataset.v);
      if(!document.querySelector('details.case[open]:not([hidden])'))document.querySelector('details.case:not([hidden])').open=true;
    }};
    </script></html>"""


if __name__ == "__main__":
    runs = verify(ROOT / "demo/verified-runs")
    for run in runs:
        print(run["scenario_id"], run["status"], run["elapsed_seconds"], "s")
    (ROOT / "DEMO.html").write_bytes(report(runs).encode("utf8"))
    print("7 verified records. Open DEMO.html")
