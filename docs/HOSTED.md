# Hosted command center

The existing [production URL](https://command-center-five-sand.vercel.app/) serves the Next.js dashboard from `apps/command-center`. The production branch is `main`. The Vercel project uses `AEGIS_API_ORIGIN` to rewrite `/control/*` to the Python worker's HTTPS `/v1/*`. The origin must have no credentials or path. Never expose an operator token or a model key through a public environment variable.

## Operator access

The hosted page requests a temporary session from `POST /v1/operator/session` on load. The browser keeps its random token in memory and sends it only with requests to the operator workspace. It reconnects automatically on expiration. No owner credential is needed. The server creates a separate directory and state for each session, including history, monitoring, benchmarks and proof verification. Download evidence before refreshing or closing the tab. Sessions expire after 30 idle minutes, after two hours total, or on worker restart.

Visitors can run six synthetic scenarios and failure drills, monitor the bundled services, inspect logs, scan an upload without executing it, and recompute proofs. The worker allows up to 96 sessions, two simultaneous runs, two monitors and ten job starts per minute. A monitor stops after three minutes. Sessions have a budget of 35 run units. Each benchmark uses seven. If the worker is at capacity, retry later.

**Settings → Owner sign-in** accesses the separate private API. Only the owner can use the project's private history, GitHub publishing, replay integrations and outbound notifications. Use the owner token only on the trusted deployment. Disconnect to return to a new isolated operator session. Local pairing via `python start.py` or `python start.py --recover` remains separate.

## AI providers

**Offline** analyzes HTTP observations and derives a source rewrite. **Auto** is the hosted default and **Local** uses the worker's local capabilities. When both model servers are disabled, they use a lightweight TF-IDF classifier over the six seeded failures. It ranks the current evidence and can return no match. The hosted dashboard and operator routes do not send evidence to cloud models.

**Ollama** and **Docker Model Runner** appear in the launcher only when enabled on the API host. The hosted worker has neither inference service. It never attaches earlier model output. To use a local model, start the corresponding service and check **Settings → Check Providers**.

## Contract verification

- **Auto** selects the dedicated Docker verifier when configured, then the local Docker engine if installed with the Python image. With neither configured it uses the local interpreter. A failed Docker check stops the run.
- **Local interpreter** runs the pinned contract against the trusted baseline and the approved expression tree.
- **Require Docker** verifies the baseline and candidate in Docker. On the hosted deployment, the worker runs each test in a fresh Python process inside a dedicated, non-root Docker container. On a laptop this mode uses Docker Desktop with Linux containers and the local image `python:3.12-slim`. The run stops if verification is unavailable.
- **Docker CI + live local check** requires a previous failing baseline and passing candidate in Docker for the identical source trees and test contract. The API compares their combined digest and reruns the protected contract locally. The Docker result is historical. Deliberately bad patches cannot reuse it.

The hosted verifier uses `infra/docker/verify.Dockerfile` and `/health` in the same region as the API. Set a shared random `AEGIS_DOCKER_SECRET` (at least 32 bytes) on the two servers, and set `AEGIS_DOCKER_URL` on the API to the verifier's HTTPS Render origin. Keep both settings off the client. The API validates the proposal and sends only the combined digest, a fresh nonce and a timestamp. The image build derives six repairs from the broken handlers, along with six deliberately ineffective variants. Deploy the API and the verifier from the same revision. Old CI receipts are historical and cannot authorize the new digests. It authenticates each request, recomputes the digest, runs both tests and signs the response. The API checks that response against the current job. No source uploads or shell commands are supported. The Docker service reuses the container. The canary and HTTP probes run on the API host after a successful contract.

The fourth mode uses six exact Docker results from [Actions run 50381146338](https://github.com/Iamjustadityagupta/redwater-ai-oncall-automate/actions/runs/50381146338). Each row binds the generated tree, broken tree and protected contract to a verifier image and a unique execution ID. For a new repair revision, wait for the docker-verification job in the Aegis local validation workflow. Download the verified-contracts artifact, check its run and source commit, then copy docker-receipts.json to demo/fixture-checks.json and run python -m pytest tests/test_fixture_runtime.py. Commit the tested receipt with the release. The API still requires fresh failing-before and passing-after local checks, HTTP replay, plus both canary gates. The proof verifier checks the recorded Docker receipt against the installed archive. A stale or missing receipt blocks the mode.

- The saved-results build remains available without an API origin. Its seven packaged records are verified by `python -S evaluation/replay.py`. Run `python -S evaluation/public_demo.py` after changing the fixtures. The legacy `/v1/public` endpoints remain isolated.

## Deployment and smoke test

1. Keep the existing Vercel project and Python service connected to this repository. Render uses the cloud factory in `render.yaml`, one worker, a generated `AEGIS_API_TOKEN` and temporary storage. Avoid horizontal scaling without shared job and evidence storage.
2. Verify that the Python deployment tracks the intended commit. Check `/health` and `/v1/public/capabilities`. Unauthenticated requests to `/v1/state` and `/v1/history` must return 401.
3. Open the production URL in a fresh tab. Wait for Live API. Choose **Run Incident → Auto → Require Docker** and run checkout. Open **Recovery Proof**, verify the Docker execution ID, baseline exit 1 and candidate exit 0, then recompute the decision. Repeat with the bad patch drill and confirm the contract prevents recovery. Open a second tab and confirm its history is empty.
4. Set `AEGIS_DISABLE_REMEDIATION=1` on the worker to block new remediation. Existing work can finish. To serve only packaged results, remove the API origin from Vercel and redeploy.
5. To revert the release, revert the Git commit on main and verify both deployments. An immediate Vercel rollback affects only the dashboard.

The local standalone report, generated test logs, environment files and working directories are excluded from Git. A verified synthetic incident describes the seeded service only.
