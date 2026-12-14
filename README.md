# AEGIS OMEGA · AI on-call engineer

Investigate a checkout outage, inspect the proposed patch and verify recovery from saved HTTP measurements. This local rehearsal build uses bundled services and synthetic traffic. The default offline run uses a known repair, so you can evaluate the recovery checks without a model or API key.

## Hosted command center

Visitors can inspect seven recorded incidents without credentials. The operator can connect to a hosted Python worker for live synthetic incident runs, model requests and verification. See [deployment and smoke tests](docs/HOSTED.md). Keep the original Vercel project and its domain.

## Review the demo in one minute

Open **[DEMO.html](DEMO.html)** directly in a browser. Expand the checkout rollback and compare its candidate latency with the restored service. This report contains recorded results. To regenerate it from the included measurements, run the following command from the extracted project root. Only Python is required.

```powershell
python -S evaluation/replay.py
```

The replay checks seven unsigned bundles. It exits with an error if a required scenario, sample file or gate fails validation. The original local paths in error logs are private, so the portable copies omit failure logs and evidence excerpts and have fresh manifests. The raw canary and restoration samples are unchanged.

## Start here

Extract the archive into a new writable folder. Install Python 3.12 and Node.js 22 or 24 with npm on your PATH. The first launch needs internet access for dependencies and may take several minutes.

- **Windows** — Double-click **START-LIVE.cmd**. It runs `python start.py`.
- **macOS or Linux** — Run `python3 start.py` from this folder.

The launcher creates a virtual environment, installs dependencies, builds the dashboard and opens a paired browser tab. Keep the terminal open. Press Ctrl+C there to stop both services.

**Already using port 3000 or 8000?** The launcher tries the next available pair on loopback. Use the tab it opens. If the browser stays closed, open the private one-use link from the terminal within two minutes. Keep the link out of screenshots. Restart the launcher for a fresh link.

## Walk through one incident

1. Wait for **Live API**. Choose **Configure checkout run**, leave the provider on **offline** and select **Run Controlled Incident**.
2. Inspect the failing requests, diagnosis and diff. A separate contract must fail on the broken service and pass on the candidate. A canary checks a fraction of traffic before rollout.
3. Open **Recovery Proof** and select **Recompute & Verify Proof**. Compare the decision from saved measurements with the integrity check. SHA-256 detects changes relative to the saved manifest. The manifest is unsigned, so it cannot authenticate its author or rule out replacement of the entire bundle.
4. For the failure path, open **Run Incident**, enable **Simulate post-deploy fault** and run again. Look for **ROLLED_BACK**. Inspect both records in **Incident History**. Run artifacts live under `runs/`.

## Rehearse the safety paths

In **Run Incident**, select a checkout preset and then **Run Controlled Incident**. Each preset switches to offline mode and clears external actions. The benchmark always runs the six scenarios and the rollback drill offline.

| Preset | Expected outcome | Evidence to inspect |
|---|---|---|
| Recover | RESOLVED | Broken contract fails, candidate passes, canary agrees with saved proof |
| Block patch | ESCALATED | Ineffective patch fails the contract before a canary starts |
| Roll back | ROLLED_BACK | Candidate latency fails, then ten probes check the restored service |

For an emergency stop, set `$env:AEGIS_DISABLE_REMEDIATION = '1'` before launching the API. This blocks new orchestrated runs and their draft PR publication. It does not terminate an already running subprocess. Remove the variable and restart to resume.

AI diagnoses are hypotheses. The benchmark counts available diagnoses and model patches separately. Correctness requires review. A model diff that differs from the approved checkout or other scenario fixture is saved for review and blocked before host execution, even with Docker selected for the contract. This conservative policy can block a valid alternative fix.

## What the result establishes

**Live API** means a local backend is connected. A passing run measures one controlled service over a limited window. The dashboard starts without invented incidents or proof. No production deployment, autonomous merge or production MTTR is demonstrated.

For an optional local model, use **Settings → Check Providers**, then choose **ollama** for a run. Check the recorded patch source before attributing a fix to AI. A listed model only confirms inventory. Leave cloud consent unchecked for local work.

## Review the implementation

- [Architecture](docs/Architecture.pdf) follows the request through detection, repair, rollout and verification.
- [Validation](docs/VALIDATION.md) records the six scenarios, rollback drill and limits.
- [Diagnostics](docs/DIAGNOSTICS.md) covers optional read-only crash reports and source matching.
- Start with `oncall/orchestrator.py`, `apps/public-api/main.py` and `apps/command-center/app/page.tsx`. Older internal module names and the compatibility server remain for existing imports and tests.

After setup, use the Python executable in `.venv/Scripts/` on Windows or `.venv/bin/` on Unix with `-m pytest -q` for tests or `evaluation/run_hackathon_benchmark.py` for a fresh benchmark.
