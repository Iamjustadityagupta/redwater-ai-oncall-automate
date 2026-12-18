# AEGIS OMEGA | Operator guide

## Run locally on Windows

Extract the ZIP into a short, user-writable path such as `C:\AEGIS`. Use PowerShell in the folder containing `start.py`. Python 3.12 is the CI target. The packaged Windows checks used Python 3.15.2.

```powershell
python -S evaluation/replay.py
python -S -m evaluation.cross_repo
python -S -m evaluation.chaos
Start-Process .\runs\chaos\index.html
```

These commands require only Python. They rerun the recording checks, mutate five source modules and start fresh loopback services. The last command opens the newly measured dashboard. For the packaged snapshot, open [the eight drills](chaos/index.html). Logs and raw samples stay under `runs`. The full application also requires Node.js and npm. Use `python start.py --recover` for automatic dependency setup and local pairing.

## Recover using Docker CI

Choose **Run Incident** and select **Docker CI + live local check**. Select a normal recovery, then inspect **Recovery Proof**. The linked CI run covers all six seeded scenarios. A bad-patch drill has different source bytes and cannot use a passing Docker receipt. Use **Require Docker** for a fresh container job.

The equivalent PowerShell command is `python -S -m oncall.orchestrator run null-pointer-deploy --sandbox docker-ci`. Replace run and its scenario with benchmark for the full set including rollback.

## Repair new inputs with Ollama

The existing catalog keeps its strict source pins. For a new pure Python handler, use the adaptive command. Only the operator's local Ollama service receives the issue, broken expression and up to four contract examples. Replay inputs, canary cases, answer labels and reference code stay out of the prompt. With Ollama installed and running, pull the model once if needed.

```powershell
ollama pull qwen2.5-coder:7b
$env:OLLAMA_MODEL = 'qwen2.5-coder:7b'
python -m oncall.orchestrator adapt samples/adaptive/packing.py samples/adaptive/packing.json
$run = Get-ChildItem .\runs\adaptive -Directory | Sort-Object LastWriteTime -Descending | Select-Object -First 1
python -m oncall.adaptive --verify $run.FullName
Get-Content (Join-Path $run.FullName 'repair.diff')
```

Use `--offline` to forbid model inference. A deterministic optional-field rule infers a consistent default from missing and explicit inputs. On a miss, the local model proposes one expression. The separate six-service path uses AST rules first in offline and auto mode. Explicit single-provider catalog runs retain their provider-specific validation.

Provide a single `def process(payload)` with one return expression. The JSON contract has an `issue` string plus `contract`, `replay` and `canary` arrays. Each array needs 3–100 distinct mappings paired with typed scalar expectations. Across all three partitions the payloads must be disjoint. See [the runnable example](../samples/adaptive/packing.json). Choose test cases independently of the model.

The interpreter supports literal-key lookup, mapping defaults, integer arithmetic, comparisons and conditional expressions. It caps expression size, node count, nesting, integer width, mapping size and string length. It checks dead branches too. There is no import, dynamic attribute lookup, bytecode execution, filesystem primitive or arbitrary function call. Unknown constructs stop the run. No user code is installed or deployed.

A broken contract and a failing replay capture are mandatory. A fresh HTTP server then runs the proposed contract, the exact captured inputs and a separate shadow canary. The canary repeats the held-out cases to reach at least 30 requests. The budget is 250 ms p95 per candidate stage with zero incorrect responses. Any mismatch or missing response blocks promotion. The result is review-only. It cannot use the catalog GitHub publisher. The six catalog incidents still use the separate 20/80 reference canary and actual rollback.

## Grade a paraphrased cause

```powershell
$env:AEGIS_SEMANTIC_JUDGE = 'ollama'
python -m oncall.orchestrator run null-pointer-deploy --sandbox local
Remove-Item Env:AEGIS_SEMANTIC_JUDGE
```

The default offline method encodes hand-authored synonyms into 12 binary concept dimensions. Cosine similarity must reach 0.75 with a lead of at least 0.25. Negation and competing diagnoses can trigger abstention. These vectors have a deliberately limited vocabulary. The optional local judge receives the claimed cause and six class descriptions, with a fixed answer schema and an unknown class. It sees neither the scenario ID nor the expected answer. Missing citations earn no credit. Provider errors yield an unavailable grade. The signed receipt binds the model answer to the text. Recalculation validates that receipt and repeats the deterministic label comparison without contacting the model. The classifier can still be wrong.

## Protect and rotate keys

New evidence uses HMAC-SHA256 with a fresh 32-byte local secret. On first use the project creates `.aegis-private` unless `AEGIS_KEY_DIR` selects an operator-controlled directory. Keep the key directory outside all exported evidence. For a persistent Windows setup, configure it before the first run in each shell.

```powershell
$env:AEGIS_KEY_DIR = Join-Path $env:LOCALAPPDATA 'AegisOmega\keys'
python -m oncall.signing rotate
python -m oncall.orchestrator run null-pointer-deploy --sandbox local
$run = Get-ChildItem .\runs -Directory | Where-Object Name -Match '^[a-f0-9]{12}$' | Sort-Object LastWriteTime -Descending | Select-Object -First 1
python -m oncall.signing verify $run.FullName
python -m oncall recompute-proof $run.FullName
```

The active pointer changes on rotation. Old keys remain available to verify earlier runs. Removing an old key revokes its local verification capability. Restrict the directory to the operator account, back it up separately and never commit it. Any holder of an HMAC verification key can also sign. HMAC authenticates local records under this trust assumption and cannot attest to the OS, clock or identity of an operator. The seven historical recordings are pinned for read-only inspection. Their original individual manifests are unsigned.

## Verify this distribution

`python -S -m evaluation.verify_release --hashes-only` checks listed bytes offline. With `cryptography` installed, `python -m evaluation.verify_release` also verifies the Ed25519 signature over the inventory. Supply `--key-id` followed by the separately obtained SHA-256 fingerprint of the public key to reject a replacement key. Verify before editing. The release key is single-use and its private part is excluded. A bundled public key alone does not prove the publisher's identity. Additional runtime files are outside the release inventory.

## Approve a draft

1. Use the paired local dashboard. Enable Keploy and complete a fresh incident against a repository you control. A normal offline incident permits reviewing a plan only.
2. Open **Approvals**. Compare the source diff, before and after HTTP results, latency bars, reference and candidate outcomes, and HMAC status.
3. Enter the target repository and select **Generate Draft PR Plan**. Check the target path and digest. The plan binds them to the candidate, trace, canary and incident.
4. For an eligible run, enter the final eight digest characters, check the explicit authorization box and select **Approve & Open Draft PR**. The operator API consumes a ten-minute, single-use token. An expired or consumed token requires a new plan.
5. The server rechecks evidence, Keploy binding, the protected contract and remote baseline. Only then can the GitHub CLI create a branch and draft. Inspect the remote state following any partial network failure. The trusted Python adapter retains its explicit digest and network-consent interface for programmatic use.

Never put a secret in the diff or inputs. The hosted visitor interface has no publication route. A token is an operator-session safeguard. It cannot prove a human was physically present.

## Reproduce the test record

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm ci --prefix apps/command-center
.\.venv\Scripts\python.exe -m coverage run -m pytest -q -rs
.\.venv\Scripts\python.exe -m coverage report
.\.venv\Scripts\python.exe -m coverage json -o coverage.json
node apps/command-center/check-approvals.cjs
Push-Location apps/command-center
npx tsc --noEmit
npm run build
Pop-Location
```

The GitHub Actions workflow `recovery-drills.yml` runs on pushes, pull requests, manual dispatch and a weekly schedule. Each job runs the real loopback workload, compares terminal states, writes the job summary and uploads the HTML dashboard, JSON results and synthetic raw samples. It does not publish secrets or require service credentials. A remote run requires the workflow to be committed to a repository with Actions enabled.
