# Hosted command center

The existing [production URL](https://command-center-five-sand.vercel.app/) serves the Next.js dashboard from `apps/command-center`. The production branch is `main`. The Vercel project uses `AEGIS_API_ORIGIN` to rewrite `/control/*` to the Python worker's HTTPS `/v1/*`. The origin must have no credentials or path. Never expose an operator token or a model key through a public environment variable.

## Operator access

The hosted page requests a temporary session from `POST /v1/operator/session` on load. The browser keeps its random token in memory and sends it only with requests to the operator workspace. It reconnects automatically on expiration. No owner credential is needed. The server creates a separate directory and state for each session, including history, monitoring, benchmarks and proof verification. Download evidence before refreshing or closing the tab. Sessions expire after 30 idle minutes, after two hours total, or on worker restart.

Visitors can run six synthetic scenarios and failure drills, monitor the bundled services, inspect logs, scan an upload without executing it, and recompute proofs. The worker allows up to 96 sessions, two simultaneous runs, two monitors and ten job starts per minute. A monitor stops after three minutes. Sessions have a budget of 35 run units. Each benchmark uses seven. If the worker is at capacity, retry later.

**Settings → Owner sign-in** accesses the separate private API. Only the owner can use the project's private history, GitHub publishing, replay integrations and outbound notifications. Use the owner token only on the trusted deployment. Disconnect to return to a new isolated operator session. Local pairing via `python start.py` or `python start.py --recover` remains separate.

## AI providers

The incident selector lists Offline, Auto, Local, Ollama, Docker Model Runner, Gemini and Gemini Alt. Offline uses a known repair. Check **Settings → Check Providers** to see the API server's model inventory. Normal runs may fall back to the bundled repair, with provider attribution shown in the result. Strict provider tests require a configured route and do not fall back.

- Ollama and Docker Model Runner require a reachable model on the API host. The default Render configuration disables both. For laptop models use the local launcher.
- Gemini requires a separate server-side `GEMINI_API_KEY` and `GEMINI_FREE_PROJECT_CONFIRMED=true` for a confirmed non-billed project. Both Gemini modes share that key and need explicit consent for cloud inference. Enabling cloud calls for visitors consumes the project's model quota.
- The saved-results build remains available without an API origin. Its seven packaged records are verified by `python -S evaluation/replay.py`. Run `python -S evaluation/public_demo.py` after changing the fixtures. The legacy `/v1/public` endpoints remain isolated.

## Deployment and smoke test

1. Keep the existing Vercel project and Python service connected to this repository. Render uses the cloud factory in `render.yaml`, one worker, a generated `AEGIS_API_TOKEN` and temporary storage. Avoid horizontal scaling without shared job and evidence storage.
2. Verify that the Python deployment tracks the intended commit. Check `/health` and `/v1/public/capabilities`. Unauthenticated requests to `/v1/state` and `/v1/history` must return 401.
3. Open the production URL in a fresh tab. Wait for Live API, inspect all seven provider choices, run checkout and recompute its proof. Open a second fresh tab and confirm it has no history from the first.
4. Set `AEGIS_DISABLE_REMEDIATION=1` on the worker to block new remediation. Existing work can finish. To serve only packaged results, remove the API origin from Vercel and redeploy.
5. To revert the release, revert the Git commit on main and verify both deployments. An immediate Vercel rollback affects only the dashboard.

The local standalone report, generated test logs, environment files and working directories are excluded from Git. A verified synthetic incident describes the seeded service only.
