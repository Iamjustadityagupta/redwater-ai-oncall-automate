import argparse
import json
from pathlib import Path
import sys
import zipfile
from .evidence import collect
from .providers import gemini_diagnose
from .workflow import execute


def main():
    from packages.local_config import load_local_env
    from packages.domain_loader import domain
    load_local_env()
    gateway=domain("domains.04-agentic-intelligence.model-gateway.omega_ai")
    parser = argparse.ArgumentParser(description="Controlled on-call engineer starter")
    sub = parser.add_subparsers(dest="command", required=True)
    diagnostic=sub.add_parser('doctor', help='Check Docker and optional AI configuration')
    diagnostic.add_argument('--probe-local',action='store_true',help='Read local model inventories, no inference')
    diagnostic.add_argument('--resources',action='store_true',help='Read NVIDIA and Docker resource metadata')
    memory=sub.add_parser('remember',help='Store a locally verified recovery receipt (not AI training)')
    memory.add_argument('folder'); memory.add_argument('--db',default='incident-memory.sqlite3')
    history=sub.add_parser('memory',help='List local recovery receipts'); history.add_argument('--db',default='incident-memory.sqlite3')
    telemetry=sub.add_parser('telemetry',help='Compare last numeric sample against historical baseline'); telemetry.add_argument('file')
    proposal = sub.add_parser('propose', help='Generate a reviewable checkout patch with Gemini or local models')
    proposal.add_argument('--provider', choices=[m for m in gateway.MODES if m!='offline'], default='auto')
    proposal.add_argument('--evidence', required=True)
    proposal.add_argument('--output', required=True)
    proposal.add_argument('--allow-external', action='store_true')
    review = sub.add_parser('verify-proposal', help='Verify an explicitly reviewed patch in Docker only')
    review.add_argument('folder')
    review.add_argument('--approve-sha256', required=True)
    proof = sub.add_parser("verify-proof", help="Independently check saved incident file hashes and audit chain")
    proof.add_argument("folder")
    rec = sub.add_parser("recompute-proof", help="Recalculate recorded canary gates independently")
    rec.add_argument("folder")
    serve = sub.add_parser("serve", help="Open the local incident dashboard")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--open", action="store_true")
    demo = sub.add_parser("demo", help="Run actual local HTTP failure and controlled recovery")
    demo.add_argument("--output", default="runs")
    demo.add_argument("--docker", action="store_true", help="Verify fixture in restricted Docker container")
    demo.add_argument("--provider", choices=gateway.MODES, default=None)
    demo.add_argument("--allow-external", action="store_true")
    demo.add_argument("--gemini", action="store_true", help="Legacy alias for Gemini with explicit synthetic evidence consent")
    demo.add_argument("--simulate-bad-patch", action="store_true")
    demo.add_argument("--simulate-postdeploy-failure", action="store_true")
    demo.add_argument("--insufficient-traffic", action="store_true")
    demo.add_argument("--latency-fault", action="store_true")
    ingest = sub.add_parser("ingest", help="Read selected evidence files; never execute or modify them")
    ingest.add_argument("--root", required=True)
    ingest.add_argument("--files", nargs="+", required=True)
    ingest.add_argument("--output", default="evidence.json")
    analyze = sub.add_parser("analyze", help="Explicitly send a reviewed evidence bundle to a selected provider")
    analyze.add_argument("--provider", choices=[p for p in gateway.MODES if p!='offline'], default="auto")
    analyze.add_argument("--evidence", required=True)
    analyze.add_argument("--output", default="diagnosis.json")
    analyze.add_argument("--allow-external", action="store_true")
    scan = sub.add_parser('scan', help='Read-only repository bug scan (folder, ZIP or source file)')
    scan.add_argument('target')
    scan.add_argument('--output', default='repository-report.json')
    scan.add_argument('--deep', action='store_true', help='Python cross-file intelligence and review plans')
    scan.add_argument('--query', help='Optional local lexical symbol/path search (implies --deep)')
    scan.add_argument('--ai', action='store_true', help='Review bounded source windows with AI failover')
    scan.add_argument('--provider', choices=[m for m in gateway.MODES if m!='offline'], default='auto')
    scan.add_argument('--allow-external', action='store_true')
    scan.add_argument('--max-ai-calls', type=int, default=2)
    args = parser.parse_args()
    if args.command in ('remember','memory','telemetry'):
        from .singularity import remember,receipts,read_telemetry
        value=remember(args.folder,args.db) if args.command=='remember' else receipts(args.db) if args.command=='memory' else read_telemetry(args.file)
        print(json.dumps(value,indent=2)); return 0
    if args.command == 'scan':
        from .repository import scan, ai_review, save_report
        report, sources = scan(args.target, deep=args.deep or bool(args.query), query=args.query)
        if args.ai: ai_review(report,sources,consent=args.allow_external,max_calls=args.max_ai_calls,mode=args.provider)
        print(f"Scanned {report['files_scanned']} files; {len(report['findings'])} static findings")
        print(f"Report: {save_report(report,args.output)}")
        if report.get("intelligence"): print(f"Deep analysis: {len(report['intelligence']['symbols'])} symbols; {len(report['intelligence']['import_edges'])} import edges; {len(report['intelligence']['additional_findings'])} additional findings")
        if report['ai']: print(f"AI review: {report['ai']['status']}; {len(report['ai']['findings'])} hypotheses")
        return 2 if report['ai'] and report['ai']['errors'] else 0
    if args.command == 'doctor':
        from .runner import doctor
        result={**doctor(), "ai_modes_configured":gateway.readiness(), "ai_readiness_note":"Configuration only; local generation not verified", "failover_order":["gemini","gemini-alt","ollama","docker-model","deterministic","safe-escalation"]}
        if args.probe_local: result["local_model_inventory"]=gateway.probe_local()
        if args.resources:
            from .singularity import resources
            result["resources"]=resources()
        print(json.dumps(result, indent=2))
        return 0
    if args.command == 'verify-proposal':
        from .proposals import review_and_verify
        result = review_and_verify(args.folder, args.approve_sha256)
        print(json.dumps(result, indent=2))
        return 0 if result['passed'] else 2
    if args.command == 'propose':
        from .proposals import prepare
        from .providers import gemini_propose
        path = Path(args.evidence)
        if path.stat().st_size > 2*1024*1024:
            raise ValueError('Evidence bundle too large')
        result = prepare(json.loads(path.read_text(encoding='utf-8')), args.output, lambda evidence: gateway.propose(evidence,args.provider,consent=args.allow_external))
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "recompute-proof":
        from packages.domain_loader import domain
        result = domain("domains.09-verification.evidence-integrity.recompute").recalculate(args.folder)
        print(json.dumps(result, indent=2))
        return 0 if result["valid"] else 2
    if args.command == "verify-proof":
        from .proof import verify_proof
        result = verify_proof(args.folder)
        print(json.dumps(result, indent=2))
        return 0 if result["valid"] else 2
    if args.command == "serve":
        from .server import serve
        serve(args.port, args.open)
        return 0
    if args.command == "demo":
        if args.gemini and args.provider is not None: raise ValueError("Use --provider or --gemini, not both")
        incident, folder = execute(args.output, args.docker, args.gemini,
                                   args.simulate_bad_patch, args.simulate_postdeploy_failure,
                                   insufficient_traffic=args.insufficient_traffic, latency_fault=args.latency_fault,
                                   ai_mode=args.provider or ("gemini" if args.gemini else "offline"), consent_external=args.allow_external or (args.gemini and args.provider is None))
        print(f"\nStatus: {incident['status']}\nReport: {folder / 'report.html'}")
        return 0 if incident["status"] == "RESOLVED" else 2
    if args.command == "ingest":
        result = collect(args.root, args.files)
    else:
        path = Path(args.evidence)
        if path.stat().st_size > 2 * 1024 * 1024:
            raise ValueError("Evidence bundle too large")
        evidence = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(evidence.get("records"), list) or not evidence["records"]:
            raise ValueError("Evidence bundle has no records")
        result = gateway.analyze(evidence,args.provider,consent=args.allow_external)
    destination = Path(args.output)
    # Never overwrite an input file or a previous analysis by accident.
    with destination.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
    print(f"Saved {destination.resolve()}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, RuntimeError, zipfile.BadZipFile, NotImplementedError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(2)
