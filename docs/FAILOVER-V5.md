# V5 Sovereign — automatic intelligence failover

## Windows quick start
Extract to a NEW directory (do not overwrite V4). In PowerShell, open the extracted directory containing start.py. Run:

```powershell
Copy-Item .env.example .env
notepad .env
```

Copy only your Gemini API key from your old local configuration. Verify in Google AI Studio that the key belongs to a **free, non-billed** project, then set `GEMINI_FREE_PROJECT_CONFIRMED=true`. The application cannot independently inspect your billing account; the flag is your attestation, not a billing guarantee. Leave it false to keep cloud disabled. Default candidates are `gemini-3.5-flash` (previously successful on your V4), `gemini-3.5-flash-lite` (alternative). Check current access/pricing: https://ai.google.dev/gemini-api/docs/pricing and https://aistudio.google.com/rate-limit. Free quotas are finite. No paid fallback or cloud tooling is included. If shell variables from V4 override the new .env, clear them before running:

```powershell
Remove-Item Env:GEMINI_MODEL,Env:GEMINI_FALLBACK_MODEL,Env:GEMINI_FREE_PROJECT_CONFIRMED -ErrorAction SilentlyContinue
python -m oncall doctor
python -m oncall demo --provider auto --allow-external --docker
```

The `--docker` flag requires Docker Desktop and the `python:3.12-slim` image. No Docker Model Runner is required for the sandbox. Do not confuse these components. `--allow-external` explicitly allows the redacted evidence to be sent to Google. Without that flag, auto skips both cloud routes. To force local-only: `python -m oncall demo --provider local --docker`.

## Local inference (optional)
Install Ollama for Windows from https://ollama.com/download/windows, enable local-only operation (`OLLAMA_NO_CLOUD=1` in the Ollama service environment, restart Ollama; check its current settings), and pull a local model once:

```powershell
ollama pull qwen2.5-coder:7b
ollama run qwen2.5-coder:7b "Explain Python division by zero"
python -m oncall demo --provider ollama --docker
```

Ollama must listen on 127.0.0.1:11434 and use an actually downloaded local model. Do not configure remote/cloud runners. GPU inference depends on runtime support. This integration uses the native `/api/chat` endpoint with JSON format, streaming off, 8192 context, 2048 max output, and unload request; serialized model calls limit GPU contention. Lower memory settings or smaller local model may be needed. A local diagnosis uses bounded verbatim evidence prefixes (up to ~8 KB total), not the entire repository; quotes are validated against the supplied window. Local model quality and performance are not guaranteed.

Docker Model Runner is optional and independent. Enable host TCP port 12434, bind localhost only; fix llama.cpp backend before pulling a model. Set the exact `DOCKER_MODEL_RUNNER_MODEL` value to match `docker model ls`. The adapter posts to `http://127.0.0.1:12434/engines/v1/chat/completions`, without a key. Verify the backend actually runs before selecting `--provider docker-model`. Docs: https://docs.docker.com/ai/model-runner/api-reference/. If your missing GPU utility persists, leave it unavailable; auto falls back to deterministic rules. No automatic backend installs or model downloads occur in Aegis itself. Local HTTP bypasses environment proxies and rejects redirects.

## Commands and behavior

- `python -m oncall demo --provider auto --allow-external --docker` — full ordered chain, per-attempt audit, controlled fixture only.
- `python -m oncall demo --provider local --docker` — Ollama → Docker Model Runner → deterministic → escalation; no cloud HTTP.
- `python -m oncall demo --provider gemini --allow-external --docker` — strict primary, failure escalates (same behavior as V4). `gemini-alt`, `ollama`, and `docker-model` are also strict modes.
- `python -m oncall demo --docker` — existing offline deterministic mode unchanged.
- `python -m oncall scan .\demo\repository-sample --ai --provider auto --allow-external --max-ai-calls 1 --output ai-report.json` — static scan plus AI review of one source window; up to four distinct route attempts per window. Failed routes are skipped for the rest of the scan; static findings remain if all fail. `--max-ai-calls` is a window/batch cap (1–4), not a total network-request cap for auto. Use a new output filename on each run.
- `python -m oncall analyze --provider local --evidence evidence.json --output diagnosis.json` — advisory evidence analysis; unknown evidence escalates if no model succeeds. No automatic arbitrary repair.
- `python start.py` — dashboard, choose Automatic failover or Local-only failover. Cloud checkbox optional in auto; required for direct Gemini.

No retry storms within one routed task. HTTP 429/503, unavailable backends and malformed/unsupported evidence responses cause fallback. Shared-key HTTP 401/403 skips both cloud models. Duplicate Gemini IDs are attempted only once per routed task. No cross-run circuit breaker. Each attempt has a network socket timeout (35s cloud, 90s local); not a hard end-to-end deadline. Local API endpoint is fixed loopback. Only the bundled checkout fixture can be repaired automatically; protected contract, policy and canary remain mandatory. AI suggestions on imported projects remain review-only. A deterministic scan is not proof of absence of bugs. `doctor` checks configuration and Docker readiness, not live model generation. `python -m oncall doctor --probe-local` additionally checks local model inventories without generation; MODEL_LISTED does not prove inference works. The evidence record and local service audit report actual selection and reasons; a successful AI response is advisory, not proof.

## Validation and limitations
See `V5-TEST-RESULTS.txt` for the actual test output. The environment used for packaging does not have Docker or your GPU/API credentials. Mock provider-wire tests verify routing logic, not live inference. Real local HTTP fixture recovery is exercised without Docker in the build environment; on your laptop rerun with `--docker`. No paid providers are used. Older architecture files and samples describe previous versions; they are not evidence of V5 capabilities. No claims of 10,000× performance, unlimited Gemini usage, or production-grade arbitrary repairs.
