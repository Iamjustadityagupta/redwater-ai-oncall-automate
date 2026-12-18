# Hack Days integration pack (V6.4)

Existing dashboard and demo remain intact. Launch `python start.py`, select **Command center**. No external requests on startup. No new required Python packages; optional MCP SDK and external CLI installations are separate. Configure only free/claimed plans; expiry and billing are your responsibility. Do not upload `.env`.

## 1. Olostep
Claim 5,000 credits through your Homingo dashboard, confirm billing is disabled / free balance is sufficient, obtain API key. Set `OLOSTEP_API_KEY` and `AEGIS_OLOSTEP_CREDITS_CONFIRMED=true` in local `.env` or PowerShell session. Search only public error phrases. Dashboard or `python -m oncall.hackdays knowledge "Python ZeroDivisionError documentation" --allow-external`. Results are references, not proof; review and paste relevant excerpts into Your logs for local AI investigation. No automatic cloud sharing or scraping. Docs: https://www.olostep.com/api-endpoints

## 2. Kubernetes
With a local test cluster and kubectl installed, check `kubectl config get-contexts`. Use a restricted kubeconfig, not a production administrator credential. `python -m oncall.hackdays kubernetes --context docker-desktop --namespace aegis-demo` or Command center. A supplied example Namespace/Role is optional; an admin must bind a suitable identity separately. Do not apply to production. Only get pods/deployments/events; reports omit logs, event messages, secrets and specs. The CLI does not enforce the external user's RBAC privileges, so use least privilege. Copy reviewed snapshot into Your logs if desired.

## 3. Full eligible-window audit
`python -m oncall.hackdays audit . --provider ollama --max-windows 32` then use `--offset` equal to next_offset if needed (same unchanged repository). Increase budget up to 2000 if desired. Each run includes a static/deep snapshot plus bounded 30-line local AI windows. Failed, sensitive, unsupported and oversized portions are reported; do not confuse selected-window completion with correctness. Reports in `runs/hackdays`. No target execution. The full run can be long; sample first.

## 4. Semantic contract sandbox
Prepare clean baseline and candidate directories with only Python/JSON files, separate trusted `contract.py` outside both directories. Contract receives source directory as argv[1]; on reproduced assertion failure print `AEGIS_CONTRACT_FAIL` and exit 1; on successful independent checks print `AEGIS_CONTRACT_PASS` and exit 0. Do not use AI-generated contract as trusted without review. `python -m oncall.hackdays semantic baseline candidate contract.py` displays exact approval digest. Repeat with `--approve-sha256 DIGEST` to run both in restricted Docker, no network or host fallback, existing python:3.12-slim image. No deployment. Test coverage is finite; malicious candidate code can attempt to spoof in-process checks. Not a security proof.

Example from the project root (PowerShell):

```powershell
$b = '.\demo\hackdays-semantic\baseline'; $c = '.\demo\hackdays-semantic\candidate'; $t = '.\demo\hackdays-semantic\contract.py'
$r = python -m oncall.hackdays semantic $b $c $t | ConvertFrom-Json
python -m oncall.hackdays semantic $b $c $t --approve-sha256 $r.approval_sha256
```

## 5. Keploy

The incident runner always performs its own HTTP replay. To add Keploy for publication, install the CLI and enable the candidate option in the private Settings panel or use the following command.

```bash
python -m oncall.orchestrator run null-pointer-deploy --sandbox local --keploy-command candidate
```

A disposable suite uses the checked-in v1beta1 HTTP recording format and a fresh reference service. The candidate uses the pinned runner on port 8080, which must be available. The original recordings under `keploy/` describe the legacy demo. AEGIS checks the log, unique request IDs, revision, status and count against the scenario. A missing CLI or incomplete replay blocks the requested run. Exercise live Keploy in your staging environment before relying on the integration. The separate operator diagnostic CLI cannot authorize GitHub publication.

## 6. Bitsbee Ops
Claim two months in Homingo, use the vendor's remote MCP URL https://api.homingo.co.in/ops/mcp in a supported host (e.g. VS Code). The included `integrations/hackdays/vscode-mcp.example.json` describes both the remote server and local Aegis read-only MCP server. Merge into `.vscode/mcp.json` only if desired, do not overwrite other entries. For local server install optional MCP SDK in a compatible Python environment (`python -m pip install mcp`; use Python 3.12 if your 3.15 environment cannot install it). Use the host's browser sign-in to authorize Bitsbee, prefer read-only, disable automatic tool execution. Aegis exposes only `incident_summary` (ID and status). An MCP-capable host is required to coordinate tools; no direct unattended remote control or approval bridge is claimed. No paid model required by Aegis; host's own licensing applies. See https://ops.homingo.co.in/connect .

## 7. n8n
Import the inactive workflow example, configure Header Auth credential `X-Aegis-Token`, add your desired notification node and activate the workflow. Set `AEGIS_N8N_WEBHOOK` to the production URL (HTTPS or localhost HTTP) and `AEGIS_N8N_TOKEN` locally. `python -m oncall.hackdays notify INCIDENT_ID --allow-external` or Command center. Sends only terminal status and ID; no public ingress to Aegis and no automatic execution or auto-approval. Verify n8n execution separately. https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/

## 8. GPU guard and dashboard
Set `AEGIS_GPU_GUARD=true` to serialize local inference across Aegis processes (not other apps) and reject requests when detected free VRAM is below 512 MiB. This conservative threshold is not a model fit estimate. Missing GPU metadata permits existing inference to continue. No external process is killed; existing Ollama keep_alive=0 is retained; Docker runner residency is not controlled. Dashboard shows actual resource snapshots, configuration (not live authentication), reports and operator actions. Existing incident UI is preserved. Premium visual redesign can follow separately.
