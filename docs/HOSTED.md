# Hosted command center

The existing [production URL](https://command-center-five-sand.vercel.app/) serves the Next.js dashboard from `apps/command-center`. The production branch is `main`. The Vercel project uses `AEGIS_API_ORIGIN` to rewrite `/control/*` to the Python worker's HTTPS `/v1/*`. The origin must have no credentials or path. Never expose an operator token or a model key through a public environment variable.

## Public and operator access

The first view shows a saved pricing recovery. It is pre-rendered so a cold worker does not block the dashboard. Live API indicates that the synthetic run endpoint is available. Select Run Incident to start a new measurement. The public worker accepts only six named scenarios and three recovery modes. It uses the offline provider, local fixture verification, no custom code, no uploads and no external actions.

Public jobs run separately from the operator directory. Each job has a random lookup key. One job runs at a time, with up to five starts per minute across the worker. The latest twelve jobs live in temporary storage until eviction or restart. Public history for new runs is held in the tab. Refreshing returns to the saved pricing run. The seven packaged runs are rechecked by `python -S evaluation/replay.py`. Regenerate the public JSON with `python -S evaluation/public_demo.py` after any changes to those fixtures.

Use the API button or a protected tool to open Operator access. The backend bearer token remains in memory until refresh or disconnect. Only enter it on the trusted deployment. For local pairing, use `python start.py` or `python start.py --recover`. The hosted client does not redeem local pairing links.

## Deployment and smoke test

1. Keep the existing Vercel project and Python service connected to this repository. Render uses the cloud factory in `render.yaml`, one worker, a generated `AEGIS_API_TOKEN` and temporary storage. Avoid horizontal scaling without shared job and evidence storage.
2. Verify that the Python deployment tracks the intended commit. Check `/health` and `/v1/public/capabilities`. Unauthenticated requests to `/v1/state` and `/v1/history` must return 401.
3. Open the production URL and check the saved pricing run. Run a fresh normal pricing incident, confirm a different incident ID and inspect all 30 candidate responses. Recompute the proof. Repeat with a failure drill if needed.
4. Set `AEGIS_DISABLE_REMEDIATION=1` on the worker to block new remediation. Existing work can finish. To serve only packaged results, remove the API origin from Vercel and redeploy.
5. To revert the release, revert the Git commit on main and verify both deployments. An immediate Vercel rollback affects only the dashboard.

The local standalone report, generated test logs, environment files and working directories are excluded from Git. A verified synthetic incident describes the seeded service only.
