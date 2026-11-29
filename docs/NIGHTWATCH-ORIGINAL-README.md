> **Historical V4 or earlier document. Not V5 setup instructions.** Use [FAILOVER-V5.md](FAILOVER-V5.md). Paid providers and old ensemble modes were removed from the executable gateway.

# Nightwatch — AI on-call engineer

A local website for running an incident, inspecting its cause and patch, and measuring recovery. Includes a read-only log importer and optional Gemini diagnosis.
Python 3.11+ recommended. The core demo requires **no third-party packages, API key, or cloud account**.
Extract the ZIP before running commands. Run commands in the folder containing this README.

On Windows you can also double-click `START-DEMO.cmd`.
If Python says `No module named oncall`, check that the current folder contains the `oncall` directory.
Older ZIPs had an extra folder: run `cd .\oncall-engineer` first. Do not add a backslash after `demo`.

## Open the website

Extract `Nightwatch-Submission.zip`. The extracted folder directly contains `start.py`, `oncall`, `web` and this README. There is no extra project-folder layer.

**Windows:** double-click `START-APP.cmd`, or run:

```powershell
python start.py
```

Your browser opens at `http://127.0.0.1:8765`. Keep the terminal open. Click **Run live demo** to produce fresh results. The initial view is clearly labeled as a recorded example.

Use **History** for saved runs and **Your logs** to inspect your own text files. No API key is needed for the controlled demo.
If port 8765 is busy, use `python start.py serve --port 8766 --open`.

The architecture is in `docs/Architecture.pdf`. Read `docs/SUBMISSION.md` for a presentation walkthrough and accurate capability claims.

## Run without the website


```powershell
python -m oncall demo
```

On macOS/Linux use `python3` if `python` is unavailable. Open the printed `runs/<incident-id>/report.html` in a browser.
The demo starts actual local HTTP processes, sends checkout requests, collects actual stack traces and metrics,
detects two failing request windows, applies a predefined one-line repair, verifies eight contract cases,
deploys the candidate locally, and checks 30 candidate requests against 120 reference requests before reporting recovery. It stops its service processes when finished.

**Honest scope:** default diagnosis and repair are deterministic, explicitly labeled fixture rules, not AI-generated.
This establishes the failure/verification machinery before connecting a model. Optional Gemini mode supplies a live diagnosis;
it still does not generate or execute arbitrary patches. Do not present this starter as a production autonomous engineer.

## What is implemented

- Real checkout HTTP API, `/health` and Prometheus-text `/metrics` endpoints.
- Timestamped JSONL service logs with request IDs, revision, status, latency and real exception tracebacks.
- Known-good baseline, deliberate bad deployment, two-window probe alert, evidence capture and one-line patch diff.
- Protected regression tests outside the candidate folder; before/after verification.
- Local staging deployment, measured recovery, escalation, rollback, SQLite incident history and HTML report.
- Read-only UTF-8 evidence ingestion with line numbers, hashes, size limits and basic secret redaction.
- Optional Gemini diagnosis adapter with structured output and validated evidence citations.
- Restricted Docker verification option; local execution is only for the bundled trusted fixture.

## Not implemented yet

Continuous production monitoring, Alertmanager webhooks, alert deduplication across runs, LangGraph orchestration,
crash resume, arbitrary AI-generated patch execution, GitHub PRs, production approval UI, remote deployment,
language-specific build adapters, embeddings and production-grade isolation. No claim of universal repair.
The current monitoring and state machine are ordinary Python, not Prometheus/Alertmanager/LangGraph services.
`/metrics` is available so a later Prometheus integration does not require redesigning the app.

## Test the failure paths

```powershell
python -m unittest discover -s tests -v
python -m oncall demo --simulate-bad-patch
python -m oncall demo --simulate-postdeploy-failure
```

The last two commands intentionally exit with code 2. The first blocks deployment; the second explicitly injects
a post-deployment gate failure and restores the known-good fixture. Its report labels the fault injection;
it is not a claim that the healthy candidate actually failed checkout traffic.

## Container verification (optional)

Start Docker Desktop with Linux containers, then:

```powershell
docker pull python:3.12-slim
python -m oncall demo --docker
```

Only contract verification runs in Docker; the bundled service still runs locally on loopback.
The container has no network, no secrets, a read-only filesystem and bind mounts, a non-root user,
dropped capabilities, and CPU/memory/process limits. It never receives a Docker socket.
This is a starting point, not a hardened hostile-code execution service. Arbitrary uploads are never executed.
The local verifier is a subprocess, **not a sandbox**.

## Use real software logs and source files

Yes: real systems produce application logs, HTTP access logs, database logs, stack traces and metrics.
The generated demo logs have the same kind of fields and are produced by real requests, not invented answers.
For external incidents, export a small time window and select only the files you need.

```powershell
python -m oncall ingest --root samples --files application.log nginx-access.log error.jsonl config.yaml service.ts --output evidence.json
```

Open `evidence.json` and review its contents locally. No network call occurs during ingest.
To use your own files, replace `samples` with the selected evidence directory and list paths relative to it.
Files are not modified. Existing output files are not overwritten. Use a new output name for each import.

Supported as text: `.log .txt .json .jsonl .ndjson .csv .yaml .yml .toml .ini .conf .xml .py .js .ts .tsx .jsx
.java .go .rs .cs .cpp .c .h .sql .sh .ps1 .md .properties`.

Limits: UTF-8 only, 256 KiB per file, 1 MiB total raw data, 30 accepted files. Oversized, binary and unsupported
files are reported as skipped. Traversal and resolved paths outside the root are rejected.
The importer is generic text extraction, not a semantic parser for every language or format.
ZIPs, images, PDFs, encrypted logs and binary dumps need separate trusted extraction adapters.
Redaction is best-effort: it does not guarantee removal of personal data, every credential format or proprietary code.

## Enable live Gemini diagnosis

Choose a currently available model and check its quota/free-tier eligibility in Google AI Studio.
Do not assume every Gemini model is free. You do not need Claude, Composio, n8n or a second model.

```powershell
python -m pip install -r requirements-ai.txt
# Read the key locally without putting it into a command-history string:
$keyInput = Read-Host 'Gemini API key' -AsSecureString
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new('', $keyInput).Password
$env:GEMINI_MODEL = Read-Host 'Available Gemini model ID'
python -m oncall demo --gemini
```

For an external bundle **after reviewing and redacting it**:

```powershell
python -m oncall analyze --evidence evidence.json --allow-external --output diagnosis.json
```

This explicitly sends the bundle to Google. The model only returns a diagnosis; it has no tools or credentials
for your services. There is no silent offline fallback if the API fails. A failed live demo diagnosis escalates.
The `.env.example` file is a template; this starter does not automatically load `.env`.
The optional SDK dependency is unpinned until your team verifies an available version; lock it after a successful live integration test.
Live credentials and account quota were not available during authoring, so the Gemini API call has not been integration-tested.

Official references checked during authoring:
- https://aistudio.google.com/docs/get-started
- https://aistudio.google.com/docs/structured-output
- https://ai.google.dev/gemini-api/docs/pricing

## Repository map

| Path | Responsibility |
|---|---|
| `demo_service/app.py` | Intentionally broken checkout service |
| `oncall/workflow.py` | Controller, traffic, detection, repair, deployment and rollback |
| `oncall/evidence.py` | Read-only file ingestion and best-effort redaction |
| `oncall/providers.py` | Optional live Gemini adapter |
| `oncall/runner.py` | Local fixture / Docker contract verification |
| `protected_tests/verify_contract.py` | Independent checkout contract |
| `oncall/report.py` | Escaped standalone HTML incident report |
| `tests/test_system.py` | Evidence and end-to-end failure-path tests |
| `samples/` | Clearly synthetic examples of common operational file formats |
| `docs/Architecture.pdf` | Plain-language architecture on white pages |
| `web/` and `oncall/server.py` | Dashboard and local API |
| `start.py` / `START-APP.cmd` | Reliable website launchers |
| `docs/TEAM_HANDOFF.md` | Suggested work ownership and acceptance criteria |

## Next implementation milestone

Add a second service and a real Alertmanager webhook; persist alert fingerprints and service locks.
Then introduce LangGraph around the already-tested operations. Add reviewable model-generated patch proposals
before expanding execution. Each language needs its own verified build/test/replay/deploy adapter.
Keep a human approval gate for production changes and never equate a passing unit test with live recovery.

## Provide your own incident input

1. Open **Your logs** and enter the service name and symptoms.
2. Add the approximate time (with timezone) and recent changes.
3. Paste relevant log lines, attach text files, or use **Try a sample incident**.
4. Click **Prepare incident**. Review matching error lines, evidence IDs and missing context.
5. Download the bundle, or configure Gemini, review the data and request diagnosis.

Local summaries are text checks, not an AI root-cause finding. Uploaded code is not executed or repaired.
Inputs stay in browser memory until you download them or explicitly send them to Gemini. Refreshing clears the form.
Changes to an input invalidate the prepared bundle; prepare it again before diagnosis.

Next milestone: test live Gemini diagnosis on the synthetic sample; then add model-proposed patches and language-specific independent verification. Continuous alert intake comes after this manual input path works.

## Team architecture improvements

Read `docs/ARCHITECTURE-COMPARISON.md` for the comparison with the team's platform design.
The controlled workflow now enforces an exact-change/local-staging repair policy, records separate recovery gates,
and saves a hash-linked audit trail and evidence manifest. Inspect policy and recovery details in **Test results**.

After a new demo run, check the saved evidence independently:

```powershell
python -m oncall verify-proof runs/<incident-id>
```

Replace `<incident-id>` with the actual run directory. The unsigned manifest checks integrity relative to itself;
it does not authenticate evidence or prove a production SLO. Historical runs made before this revision lack manifests.

## Recovery verification update

See `docs/RECOVERY-PROTOCOL.md` for the implemented protocol and `docs/JUDGE-REVIEW.md` for the current submission assessment.
New website scenarios: **Too little traffic** gives INCONCLUSIVE; **Slow responses** causes rollback even when outputs are correct.
The driver routes synthetic requests 20/80 between local candidate and reference processes. It records p95 latency and throughput.
The gate checks test results, correctness, errors, sample count, elapsed window and latency. No production traffic is used.

## Reviewed AI patches (new CLI workflow)

The dashboard and trusted demo work without Docker. AI-generated Python is never executed on the host. This first adapter supports the bundled checkout service only; arbitrary uploaded source files are evidence, not executable repair targets.

1. Start Docker Desktop using Linux containers.
2. Run `docker pull python:3.12-slim` once, then `python -m oncall doctor`.
3. Install `python -m pip install -r requirements-ai.txt`. Configure GEMINI_API_KEY and GEMINI_MODEL locally. Never share your key in a submission or chat.
4. Review an evidence bundle produced by the input/import workflow. Generate a proposal with explicit external-data consent:

```powershell
python -m oncall propose --evidence evidence.json --output proposals/review-1 --allow-external
```

5. Read `proposals/review-1/patch.diff` and `proposal.json`. After review, copy candidate_sha256 into:

```powershell
python -m oncall verify-proposal proposals/review-1 --approve-sha256 YOUR_REVIEWED_DIGEST
```

The verifier reproduces the original failure, then tests the candidate in a separate restricted container. Containers have no network, a read-only filesystem, limited CPU/memory/processes, and no API credentials. The controller removes its own containers after completion or timeout. No image is implicitly pulled and there is no host fallback.

The result is saved as verification.json. SANDBOX_PASSED means only that the checkout regression contract passed; it does not mean deployment or recovery verification succeeded. Generated patches are not deployed by this workflow. The existing controlled demo remains the end-to-end recovery demonstration. The new proposal workflow is CLI-only.

Current validation: four proposal/control tests pass. Docker is installed but its engine was stopped during development; actual container execution and live Gemini output have not yet been validated. The verifier imports code inside its container; this is a development boundary, not a hardened hostile-code service. Production verification should probe a separate candidate service from an independent verifier.
