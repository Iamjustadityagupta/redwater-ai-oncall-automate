# AEGIS OMEGA

AEGIS reproduces an incident, proposes a bounded change and checks whether the running service recovers. The six included services use real loopback HTTP requests with synthetic inputs. Start with checkout, then compare the same edit under a deliberate latency regression.

**[Open the incident explorer](DEMO.html)** · [Pitch deck](docs/pitch-deck.html) · [Judges’ review guide](docs/JUDGE-REVIEW.md) · [Verification results](docs/VALIDATION.md)

## Review this release

| Evidence | What it checks |
|---|---|
| [Eight fault-injection drills](docs/chaos/index.html) | Six catalog repairs, one blocked edit and one latency rollback, measured on loopback HTTP |
| [Local Qwen run](docs/live-local-model.json) | A new box-packing calculation outside the six AST rules. Four contract cases, three replay requests and thirty shadow probes |
| [Cross-project benchmark](evaluation/oss/README.md) | Five pinned source modules, each with an injected missing-field regression and seven held-out inputs |
| [Operator guide](docs/OPERATOR-GUIDE.md) | Windows setup, custom repairs, semantic grading, HMAC rotation, release verification and human approval |

For the shortest local check, run `python -S -m evaluation.chaos` or double-click `START-DRILLS.cmd`. The snapshot in `docs/chaos/` is read-only. New measurements appear in `runs/chaos/`.

## Start here

| Goal | Action |
|---|---|
| Inspect the evidence immediately | Extract the ZIP, then open `DEMO.html` in a browser. Select **Rollback** to inspect the failed canary. No installation or account is needed. |
| Start the full application on Windows | Double-click `START-RECOVERY.cmd`. Use `START-LIVE.cmd` to open an empty workspace. |
| Start the full application in a terminal | Run `python start.py --recover` from the extracted folder. On macOS or Linux use `python3 start.py --recover`. |
| Recompute all seven recordings | Run `python -S evaluation/replay.py`. It checks the saved files and regenerates `DEMO.html`. |
| Run six incidents plus a rollback drill | Run `python evaluation/run_hackathon_benchmark.py`. Inspect `runs/benchmark-latest.md` and each incident directory. |

Use Python 3.12 and Node.js 22 or 24 with npm for the dashboard. On first launch the bootstrap creates a virtual environment, installs packages and builds the web app. That first installation needs internet access. The Python-only recording check and offline benchmark use the standard library. No AI token is needed.

Keep the terminal open. The launcher finds a free localhost port pair. If the browser stays closed, open the private one-use URL from the terminal within two minutes. Stop the launcher with Ctrl+C. The hosted deployment referenced by earlier versions may still serve the previous source. This ZIP contains the updated local project.

## What to try

1. Open **Command Center** after running checkout. Inspect the diff. One lookup changes to `item.get("quantity", 1)`, so explicitly invalid quantities still fail validation.
2. In **Recovery Proof**, compare incorrect responses and p95 latency before and after replay. Select **Recompute & Verify Proof**. Recalculation checks stored data without starting another service.
3. Use **Run Incident → Optional failure drills**. The bad patch fails its contract. The delayed canary passes replay first, fails the latency gate and restores the reference.
4. In **Benchmark**, compare the source of each edit with the diagnosis grade. A successful repair can have an incorrect diagnosis. A rollback can have fully consistent evidence.

For independent command-line runs use the following commands. The final two intentionally return a nonzero exit code because the candidate is not promoted.

```bash
python -m oncall.orchestrator run null-pointer-deploy --sandbox local
python -m oncall.orchestrator run memory-cache-leak --sandbox local
python -m oncall.orchestrator run division-zero-crash --sandbox local --simulate-bad-patch
python -m oncall.orchestrator run null-pointer-deploy --sandbox local --simulate-rollback
```

## How the gates work

- **Diagnosis** uses live observations, local evidence retrieval or an optional model. The grader compares a cited cause against a separate label after inference. The six known cases measure this specific rubric.
- **Repair** matches one structural regression in the broken handler. The engine derives the replacement from the source, preserves unrelated code and stops on ambiguous matches. The healthy version supplies reference traffic and rollback.
- **Execution** uses a hash-pinned local harness. Generated code enters a bounded expression interpreter as data. The full change must match an independently generated repair tree. Native execution of candidate Python requires the Docker path. New programming constructs need a reviewed rule and contract.
- **Replay** reissues the original HTTP sequence, including the cache warmup. Empty or incomplete sequences, wrong typed results, excessive latency and candidate changes block recovery.
- **Canary** routes one in five local requests to a fresh candidate. Both the candidate and reference must meet their gates. A failed canary triggers a restoration check. See [the protocol](docs/RECOVERY-PROTOCOL.md).
- **Publication** is off by default. A plan follows verified recovery. Opening a draft also requires a candidate-bound Keploy log, approval of the exact target and digest, explicit network consent, a fresh contract pass and a matching remote baseline. The standalone checkout artifact adapter is preview-only. No automatic merge or production deployment is provided.

## Providers and optional services

**Offline** uses HTTP observations and deterministic source transforms. **Auto** can route diagnosis across configured providers. It prefers an unambiguous source rule for repair. If hosted without model servers it can use local TF-IDF retrieval. Local fallback remains identified as `source-rewrite` and earns no model patch credit. Use **Strict provider** to stop on failure for a selected provider or send `allow_fixture_fallback: false` for single-provider API runs.

For Ollama, use **Settings → Check Providers** and test an installed model. The default is `qwen2.5-coder:7b`. To use another tag, launch `python start.py --ollama-model YOUR_LOCAL_TAG`. Docker Model Runner provides inference separately from contract verification. Gemini requires explicit consent and configuration. Use `python start.py --gemini` to enter a key privately for a session. Send only sanitized, public data to external providers.

**Require Docker** uses the dedicated hosted worker if configured or a local Docker engine with `python:3.12-slim` available. A selected Docker failure stops the run. Historical Docker receipts are eligible only when the exact inputs match. The [Docker CI run](https://github.com/Iamjustadityagupta/redwater-ai-oncall-automate/actions/runs/50381146338) verified all six current rewrites. Choose **Docker CI + live local check** or run `python -m oncall.orchestrator run null-pointer-deploy --sandbox docker-ci` to reproduce the full live recovery with a matched Docker receipt. Rebuild the API and verifier together when deploying. [Hosting details](docs/HOSTED.md)

**Keploy** is optional for local recovery and mandatory for draft publication. The owner must enable it before the run. AEGIS builds a private test set on an independent reference, runs the supervised candidate on port 8080 and checks a new candidate request log. The original `keploy/` directory is historical checkout data. A successful CLI exit alone cannot authorize publication. [Integration notes](docs/HACKDAYS-INTEGRATIONS.md)

## Development

Install `requirements-dev.txt` and run `npm ci` in `apps/command-center` to include the TypeScript parser test. Then run these commands from the project root.

```bash
python -m coverage run -m pytest -q -rs
python -m coverage report
python -S evaluation/replay.py
python -S evaluation/public_demo.py
```

For the dashboard, run `npx tsc --noEmit` and `npm run build` inside `apps/command-center`. CI also defines a non-root Docker worker integration job. See [the testing record](docs/VALIDATION.md) for the checks actually completed for this package.

## Code map

| Area | Files |
|---|---|
| Incident lifecycle and benchmark | `oncall/orchestrator.py` |
| Source derivation and interpretation | `oncall/repair_rules.py`, `oncall/safe_runner.py`, `oncall/catalog_pins.json` |
| Diagnosis and answer key | `oncall/diagnosis_grade.py`, `evaluation/diagnosis_labels.json` |
| Replay, publication and evidence | `oncall/replay_gate.py`, `oncall/keploy_cases.py`, `oncall/github_review.py`, `domains/09-verification/` |
| FastAPI and Next.js | `apps/public-api/`, `apps/command-center/` |
| Pinned scenarios and evidence | `demo/fault-injection/catalog/`, `demo/verified-runs/` |
| Review regressions | `tests/test_recovery_guards.py`, `tests/test_keploy_publication_gate.py` |

The operator trusts the local installation and its keys. HMAC-SHA256 authenticates fresh evidence using a rotatable secret. Original recordings remain pinned and read-only. The Ed25519 release signature covers the file inventory. See the [trust assumptions](docs/OPERATOR-GUIDE.md). The adaptive command handles single-expression Python functions and accepts a separately supplied test oracle. No arbitrary repository deployment is authorized.
