# AEGIS OMEGA V6 SINGULARITY — deep local intelligence and failover

Evidence-first local on-call engineer. Incremental V5 upgrade, not a production autonomous SRE service. No paid AI provider integration. See [setup and validation](docs/FAILOVER-V5.md).

## V6 additions

See [V6 implementation, setup and limitations](docs/V6-SINGULARITY.md), [benchmark](docs/V6-BENCHMARK.json), and [validation log](docs/V6-TEST-RESULTS.txt). New commands: `scan --deep --query`, `doctor --resources`, `telemetry`, `remember`, `memory`. No general autonomous repair or paid AI dependencies.

## Quick start (Windows / Linux / macOS)

Python 3.12 recommended; Python 3.11+ is sufficient for the original offline UI and demo. From the extracted directory containing `start.py` (the ZIP is flat, with no extra wrapper folder):

```sh
python start.py
```

Open `http://127.0.0.1:8765` if the browser does not open. On Windows you can double-click `START-APP.cmd`. The legacy Nightwatch dashboard is retained as the zero-dependency UI.

```sh
python -m oncall demo
python -m oncall demo --simulate-bad-patch
python -m oncall demo --simulate-postdeploy-failure
python -m oncall demo --insufficient-traffic
python -m oncall demo --latency-fault
python -m oncall verify-proof runs/<incident-id>
python -m oncall recompute-proof runs/<incident-id>
python -m unittest discover -s tests
```

Non-resolved scenarios intentionally exit with status 2. Each run writes a new folder, a portable HTML report, evidence, raw canary observations, audit chain and an unsigned SHA-256 manifest. A successful trial ends by stopping all fixture processes, not deploying to a production service.

## New FastAPI + Next.js command center

Terminal 1, repository root:

```sh
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements-api.txt httpx
python -m apps.public-api.serve
```

Copy the local bearer token printed in terminal 1. Terminal 2:

```sh
cd apps/command-center
npm install
npm run dev
```

Open `http://127.0.0.1:3000` and paste the token in the dashboard. Select a scenario and click Run incident. Nine views expose evidence, metrics, investigation, causal graph, remediation, policy, recovery, history and settings. Token stays in page memory. The API provides authenticated REST plus a WebSocket stream; the Next.js UI polls REST. Keep both servers local. Node 22 recommended. The frontend build needs package registry access; see validation report for what was actually run.

## Free Gemini and local AI

The new `auto` mode routes Gemini primary → Gemini alternative → Ollama → Docker Model Runner → known deterministic rule → safe escalation. Cloud calls require explicit consent AND confirmation of a non-billed project. Local-only mode skips both cloud routes. Direct provider modes are strict (no fallback). The Docker sandbox is independent of the model runner.

```powershell
python -m oncall doctor
python -m oncall demo --provider auto --docker --allow-external
python -m oncall demo --provider local --docker
python -m oncall scan .\demo\repository-sample --ai --provider auto --allow-external --max-ai-calls 1 --output ai-report.json
```

## Runtime flow

Fixture HTTP services → two-window error detector → redacted evidence → triage / hypothesis / evidence critic / causal graph → known runbook planner / risk → protected test → exact SHA-256-bound policy → synthetic 20% candidate / 80% reference canary → PASS / FAIL / INCONCLUSIVE → report, audit, memory. Failures restore known-good fixture when deployment has begun; inconclusive runs never promote. The local controller does not require Temporal, OPA or any cloud credential.

## Architecture and limits

All 11 requested domains are represented. The original tested implementation is physically migrated into domain folders; `oncall/` aliases preserve its CLI and test compatibility. Several new components are standalone algorithms or read-only integration adapters, not connected distributed services. OPA, PostgreSQL/pgvector, Redis, monitoring, Kubernetes, Helm and Terraform files are reference configuration only. Temporal has an optional unvalidated coarse-grained worker, not stage-level durability. Local approvals are not an enterprise identity system; automatic repair is restricted to the bundled fixture. See `docs/architecture/IMPLEMENTATION-MAP.md`, `docs/threat-model/BOUNDARIES.md` and `docs/FAILOVER-V5.md` before claiming readiness. Older documents, diagrams and samples are historical and may refer to retired paid providers. Historical Nightwatch docs and sample evidence are retained unchanged except for location; do not treat prior validation as new execution.
