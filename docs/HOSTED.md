# Hosted command center

The existing [production URL](https://command-center-five-sand.vercel.app/) serves the Next.js dashboard from `apps/command-center`. The production branch is `main`. The Vercel project uses `AEGIS_API_ORIGIN` to rewrite `/control/*` to the Python worker's HTTPS `/v1/*`. The origin must have no credentials or path. Never expose an operator token or a model key through a public environment variable.

## Operator access

The hosted page requests a temporary session from `POST /v1/operator/session` on load. The browser keeps its random token in memory and sends it only with requests to the operator workspace. It reconnects automatically on expiration. No owner credential is needed. The server creates a separate directory and state for each session, including history, monitoring, benchmarks and proof verification. Download evidence before refreshing or closing the tab. Sessions expire after 30 idle minutes, after two hours total, or on worker restart.

Visitors can run six synthetic scenarios and failure drills, monitor the bundled services, inspect logs, scan an upload without executing it, and recompute proofs. The worker allows up to 96 sessions, two simultaneous runs, two monitors and ten job starts per minute. A monitor stops after three minutes. Sessions have a budget of 35 run units. Each benchmark uses seven. If the worker is at capacity, retry later.

**Settings → Owner sign-in** accesses the separate private API. Only the owner can use the project's private history, GitHub publishing, replay integrations and outbound notifications. Use the owner token only on the trusted deployment. Disconnect to return to a new isolated operator session. Local pairing via `python start.py` or `python start.py --recover` remains separate.

## AI providers

The launcher exposes five modes. **Offline** runs a known repair. **Auto** is the hosted default and **Local** uses the worker's local capabilities. When both model servers are disabled, they use a lightweight TF-IDF classifier over the six seeded failures. It ranks the current evidence and can return no match. The hosted dashboard and operator routes do not send evidence to cloud models.

**Ollama** and **Docker Model Runner** can generate new output only when the selected runtime is running on the API host. In the free deployment, each uses a saved CI review for a matching patch and a fresh local recovery run. Auto presents both reviews in AI Investigation. Reviews are advisory, earn no generation credit and are never executed. A review cannot be applied to an uploaded file. For live inference, launch locally with the model server running and use **Settings → Check Providers**.

## Contract verification

- **Auto** selects live Docker if its daemon and image are available, otherwise it runs the local fixture.
- **Local fixture** executes the protected contract against the trusted baseline and candidate in separate Python processes.
- **Require Docker** is enabled only with a working Docker engine and the local image `python:3.12-slim`. The API rejects this choice if the runtime is missing.
- **Docker CI + live local check** requires a previous failing baseline and passing candidate in Docker for the identical source trees and test contract. The API compares their combined digest and reruns the protected contract locally. The Docker result is historical. Deliberately bad patches cannot reuse it.

To refresh `demo/fixture-checks.json`, run **Verify seeded repairs and model reviews** in GitHub Actions. Review the three JSON artifacts and combine them by engine. Each entry retains its CI run ID and source commit. Run `python -m pytest -q tests/test_fixture_runtime.py` to check the digests and the fresh verification path. Source or contract changes invalidate earlier results.

- The saved-results build remains available without an API origin. Its seven packaged records are verified by `python -S evaluation/replay.py`. Run `python -S evaluation/public_demo.py` after changing the fixtures. The legacy `/v1/public` endpoints remain isolated.

## Deployment and smoke test

1. Keep the existing Vercel project and Python service connected to this repository. Render uses the cloud factory in `render.yaml`, one worker, a generated `AEGIS_API_TOKEN` and temporary storage. Avoid horizontal scaling without shared job and evidence storage.
2. Verify that the Python deployment tracks the intended commit. Check `/health` and `/v1/public/capabilities`. Unauthenticated requests to `/v1/state` and `/v1/history` must return 401.
3. Open the production URL in a fresh tab. Wait for Live API, inspect all five provider choices and the four verification settings, run checkout and recompute its proof. Open a second fresh tab and confirm it has no history from the first.
4. Set `AEGIS_DISABLE_REMEDIATION=1` on the worker to block new remediation. Existing work can finish. To serve only packaged results, remove the API origin from Vercel and redeploy.
5. To revert the release, revert the Git commit on main and verify both deployments. An immediate Vercel rollback affects only the dashboard.

The local standalone report, generated test logs, environment files and working directories are excluded from Git. A verified synthetic incident describes the seeded service only.
