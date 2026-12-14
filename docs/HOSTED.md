# Hosted command center

The Next.js app ships a read-only snapshot of six recoveries and a rollback. It starts without a network request to the operator API when Vercel has no backend configured. When configured, the API recomputes the packaged measurements and the browser compares them with its copy. An outage leaves the snapshot usable. No live operations are queued for later.

## Deployment

1. In Render, create a Blueprint from this repository using the main branch and render.yaml. Use the free plan. The Python service uses one Uvicorn worker, a generated AEGIS_API_TOKEN and ephemeral storage. Do not scale horizontally without shared locking and storage.
2. Check the service URL at /health and /v1/public/replay. Expect a healthy response and seven recorded incidents. A request to /v1/state without authorization must return 401.
3. In the existing Vercel command-center project, keep the production domain, set the Git repository to this repo, production branch to main and root directory to apps/command-center. Set AEGIS_API_ORIGIN to the exact HTTPS service origin with no path. Use the preview scope first, test, then production and rebuild. Never put an API key or operator token in a NEXT_PUBLIC variable. Without an origin the Vercel build remains read-only.
4. Open Operator access on the trusted deployment. Enter the generated backend bearer token only there. The hosted app holds it in memory until refresh or disconnect. Select offline to exercise an actual synthetic incident with a known repair. Check Recovery Proof and recompute. For the rollback drill, select Roll back and confirm ten successful restoration probes.
5. For model inference set GEMINI_API_KEY in Render only. Confirm a non-billed project before setting GEMINI_FREE_PROJECT_CONFIRMED=true. Choose an available model from the gateway allowlist using GEMINI_MODEL if needed. Select Gemini and explicitly consent to sending redacted evidence and fixture source. Check the recorded provider before attributing a patch to AI. Alternative model patches require manual review.

## Operations

Free instances may sleep. Cold starts can leave the page in recorded mode while the service wakes. Run files disappear on restarts or redeploys. Only use synthetic inputs for this rehearsal. Keep external actions off unless explicitly needed. Rotate a compromised operator token in Render and restart. Set AEGIS_DISABLE_REMEDIATION=1 to block new controlled runs. To revert to the read-only dashboard remove AEGIS_API_ORIGIN and rebuild.

The public export is limited to the fixed demo/verified-runs directory. Live logs, uploads and operator history are never read by that endpoint. The unsigned replay checks measurements, not authorship. Regenerate the snapshot with python -S evaluation/public_demo.py after changing fixtures. Run python -m pytest -q tests/test_hosted.py to check the public and private boundary.
