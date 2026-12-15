# AEGIS OMEGA · AI on-call engineer

Investigate a checkout outage, inspect the proposed patch and verify recovery from saved HTTP measurements. This local rehearsal build uses bundled services and synthetic traffic. The default offline run uses a known repair, so you can evaluate the recovery checks without a model or API key.

## Hosted command center

Open [AEGIS OMEGA](https://command-center-five-sand.vercel.app/) for a fresh operator session. No sign-in or API key is needed. Select **Run checkout recovery** or use **Run Incident** to choose one of six synthetic services. Open **Recovery Proof** to recompute the decision from measured responses.

Each tab has temporary history, monitoring, evidence tools and benchmarks. The incident launcher shows all seven modes. Check **Settings** for model availability on the API server. The owner retains separate access to private runs, GitHub publishing and webhooks. See [hosting and deployment checks](docs/HOSTED.md).

## Run checkout recovery

1. Stop an older launcher with **Ctrl+C**. Extract this ZIP into a fresh, writable folder. Keep your old `runs/` folder if you want to retain those records.
2. On **Windows**, double-click **START-RECOVERY.cmd**. In a terminal, the equivalent is `python start.py --recover`. On macOS or Linux use `python3 start.py --recover`.
3. Keep the terminal open and use the new tab. The launcher starts one local checkout run. It needs no Gemini key, running Ollama server or Docker installation. The dashboard will show **Recovered** and **PASS** after the checks succeed.

Use Python 3.12 or later and Node.js 22 or 24 with npm on your PATH. The first launch needs internet to install dependencies and build the dashboard. Further runs reuse the installation. If the browser stays closed, use the private link printed in the terminal within two minutes. The launcher tries another pair of ports when 3000 or 8000 is busy. Press Ctrl+C in that terminal to stop both services.

**To open the dashboard without starting an incident**, use **START-LIVE.cmd** or `python start.py`. Select **Run checkout recovery** for the same local run, or **Run Incident** to choose a scenario and provider. Leave **Optional failure drills** closed for a normal run.

## What to check

The checkout scenario reproduces a missing `quantity` error. The bundled fix uses `item.get("quantity", 1)` and keeps validation of explicitly supplied quantities. The protected contract must fail on the original service and pass on the repaired version. The service then handles synthetic HTTP requests alongside a healthy reference. The command center reports the measured results and the actual patch source.

Open **Recovery Proof → Recompute & Verify Proof** to recheck stored measurements and file integrity. The unsigned SHA-256 manifest cannot authenticate the author or rule out replacement of a whole bundle. The recheck never creates missing samples. For an older stopped run, **Retry with known local repair** starts a separate incident with the same verification setting and no cloud, webhook or PR actions. Earlier runs keep their own evidence.

## What the result establishes

**Live API** means the backend is available. The hosted dashboard labels saved results separately. A passing run measures one controlled service over a limited window. The local dashboard starts empty unless a recovery is requested. No production deployment, autonomous merge or production MTTR is demonstrated.

For an optional local model, use **Settings → Check Providers**, then choose **ollama** for a run. Check the recorded patch source before attributing a fix to AI. A listed model only confirms inventory. Leave cloud consent unchecked for local work.

## Choose a provider

**For a local rehearsal**, launch normally. Select Ollama if it is running. The default tag is `qwen2.5-coder:7b`. To use another installed local coding model, run `python start.py --ollama-model YOUR_LOCAL_TAG`. Use a tag from `ollama list`. The launcher does not download a model. In Settings, check inventory, then test generation. Docker Model Runner is a separate model service from the Docker verification sandbox.

**For Gemini on Windows**, open the extracted folder containing `start.py`. Type `powershell` in the Explorer address bar and press Enter. Run `python start.py --gemini` instead of double-clicking the launcher. On macOS or Linux use `python3 start.py --gemini`. Confirm only if your Google AI Studio project is non-billed. Enter your key at the hidden prompt. This setup uses the key for that session without saving it to a project file. Never paste the key into a chat, screenshot, dashboard field or command argument. Existing environment settings and a local .env file are also supported.

- Without configuration, cloud options stay out of the selectors. Settings explains what is missing.
- Both routes share the key. The defaults are `gemini-3.5-flash-lite` and `gemini-3.1-flash-lite`. Availability and quotas depend on your project. The alternate route cannot fix a rejected key.
- In **Settings**, allow a fixed cloud test prompt, then test each route. This consumes quota. Incident consent is separate. Cloud incident runs may send bounded synthetic evidence, issue text and fixture source to Google. Leave cloud consent off for local work.

### When a provider is unavailable

Normal model runs automatically use the local repair for the six included scenarios if a model cannot generate a validated patch. A refused Ollama connection, a Gemini 503 and a temporary cooldown can all take this route. Expand the provider details in Command Center to inspect the reason. A local repair receives no model credit. Recovery describes the bundled service. The provider may still be offline.

- **Gemini** uses the local repair by default if generation fails. With two distinct models configured, you may choose the alternate in **If Gemini is unavailable** before giving consent. For 502, 503, 504 or a temporary cooldown the run may switch once. The alternate uses the same project quota. The explicit Gemini modes skip a second cloud call after 401, 403 or 429.
- **Optional failure drills** contains a strict model test, a bad patch test and a post-deployment rollback drill. The selection resets when you close the launcher or start a run. Deliberate failures, unsafe edits, failed contracts and failed recovery checks cannot produce a verified recovery.
- For `POST /v1/incidents/run`, omitting `allow_fixture_fallback` enables the local repair when generation fails. To require a selected model, send `allow_fixture_fallback: false` or use `--strict-provider` with `python -m oncall.orchestrator run`. Auto mode has its own fallback. Switching Gemini models requires `allow_gemini_switch: true` and cloud transmission still requires explicit consent.

**Verification sandbox.** Auto selects Docker when available, otherwise local verification. Require Docker needs Docker Desktop with Linux containers and the local image `python:3.12-slim`. If necessary run `docker pull python:3.12-slim` and reselect the option. This setting applies to contract verification. The local HTTP service still runs on the host. The quick checkout launcher uses local verification for the bundled code.

## Compare the two benchmark modes

Open **Benchmark** in the sidebar. Select the mode on that page before clicking **Run Benchmark**. The incident launcher has its own provider setting. A report always names the provider used to generate it.

| Mode | What runs | What to show |
|---|---|---|
| Offline | Six predefined repairs, followed by an offline rollback drill | Contract outcomes and verified recoveries |
| Ollama | Six requests for model-assisted diagnosis and repair, followed by the same offline rollback drill | Verified Ollama patches, local repairs and the corresponding evidence |

In Ollama mode the default local model is `qwen2.5-coder:7b`. Use **Settings → Check Providers** for inventory, then **Test Ollama** for a fixed local JSON generation check. If the connection is refused, open Ollama and retry. If the model is missing, compare the model name with `ollama list`. After a successful check, start a fresh incident. Existing evidence only covers the measurements captured during that incident. The model receives the scenario issue description and bounded source for patching. A comment in the seeded checkout code also hints at the intended behavior. Treat this as guided repair. A successful repair does not measure independent discovery of unknown bugs.

While the benchmark runs, the dashboard shows the active step. Use **Inspect** to check a run from recent history. **Export JSON** saves the latest completed summary without local folder paths. Export before starting another benchmark if you want to compare runs. Keep the original local evidence for later verification. The report alone is insufficient to recheck a run.

**Scoring.** Each recovery needs a passing contract, a resolved service, passing recovery gates, file integrity and a recomputed PASS. Timing averages include verified recoveries only. Always show the count alongside the mean. The summary distinguishes verified local repairs from model repairs. Model text is ungraded until reviewed by a person. The independent rollback drill is excluded from both the mean and model score.

**Execution boundary.** Use an isolated development environment for model runs. Only candidates matching the bundled repair can proceed to host execution. Other model patches require review. Scope checks limit changes to the body of `process(payload)` and reject unsupported calls and statements. These checks do not isolate the OS. Use the included synthetic services and keep credentials and private data out of the environment.

## Review the implementation

- [Architecture](docs/Architecture.pdf) follows the request through detection, repair, rollout and verification.
- [Validation](docs/VALIDATION.md) records the six scenarios, rollback drill and limits.
- [Diagnostics](docs/DIAGNOSTICS.md) covers optional read-only crash reports and source matching.
- Start with `oncall/orchestrator.py`, `apps/public-api/main.py` and `apps/command-center/app/page.tsx`. Older internal module names and the compatibility server remain for existing imports and tests.

After setup, use the Python executable in `.venv/Scripts/` on Windows or `.venv/bin/` on Unix with `-m pytest -q` for tests or `evaluation/run_hackathon_benchmark.py` for a fresh benchmark.
