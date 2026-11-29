# V6.8 backend extension (review-only)

This upgrade adds opt-in GPU admission for the configured Ollama `qwen2.5-coder:7b`, a bounded local Python repair adapter, a Kubernetes-to-local-AI investigation command with optional public Olostep query, and an explicitly approved GitHub draft PR publisher for the known synthetic checkout patch. The dashboard and n8n are unchanged.

## Commands (Windows PowerShell, from project root)

```powershell
python -m oncall.backend_v68 gpu --provider ollama
```

The profile assumes 4608 MiB weights, FP16 KV cache, 1024 MiB runtime overhead and 512 MiB reserve; at 4096 context the estimated cold-load requirement is 6368 MiB. It is not measured VRAM. Optional `AEGIS_GPU_PROFILE_GUARD=true` requires the existing `AEGIS_GPU_GUARD=true`; unsupported providers/models (including Docker Model Runner), multi-GPU or missing telemetry are blocked when enabled. Leave it disabled to retain existing general GPU guard and Docker-model fallback. Ollama already releases its request's model with `keep_alive=0`; no automatic stop of another workload or external model is added.

```powershell
$c = '.\demo\hackdays-semantic\contract.py'; $b = '.\demo\hackdays-semantic\baseline'; $g = '.\runs\v68-generic-'+(Get-Date -Format 'yyyyMMdd-HHmmss'); python -m oncall.backend_v68 propose --source $b --file cart.py --contract $c --issue 'total returns zero instead of multiplying price by quantity' --output $g --provider ollama
Get-Content "$g\patch.diff"; Get-Content "$g\proposal.json"
```

Review the full candidate/diff and trusted contract before approving. Then:

```powershell
$m = Get-Content "$g\proposal.json" -Raw | ConvertFrom-Json; python -m oncall.backend_v68 verify $g --contract $c --approve-sha256 $m.approval_sha256
```

Only clean bounded Python/JSON trees with one selected small Python file; no dependency install, edits to original, host execution or automatic deployment. Trusted external contract must mark failure with exit 1 / `AEGIS_CONTRACT_FAIL` and pass with exit 0 / `AEGIS_CONTRACT_PASS`. Docker isolation is not a malicious-code proof; in-process tests can be spoofed by hostile candidate. Generic adapter is not unrestricted repository repair.

```powershell
$k = Get-ChildItem '.\runs\hackdays\kubernetes-*.json' | Where-Object { (Get-Content $_.FullName -Raw | ConvertFrom-Json).namespace -eq 'aegis-demo' } | Sort-Object LastWriteTime -Descending | Select-Object -First 1; if ($k) { python -m oncall.backend_v68 investigate --snapshot $k.FullName --provider ollama }
```

Optional `--public-query 'Kubernetes ErrImagePull official documentation' --allow-external` uses existing confirmed free Olostep credits and sends only that explicit public query, not the incident evidence. Saved snapshots are historical. No mutation. Keploy remains separately verified; this is not the complete unified sponsor pipeline.

```powershell
$p = (Get-ChildItem '.\runs' -Directory -Filter 'v67-ai-repair-*' | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName; $repo = gh repo view --json nameWithOwner | ConvertFrom-Json | Select-Object -ExpandProperty nameWithOwner; python -m oncall.backend_v68 pr $p --repo $repo
```

Review the plan and patch before any publication. If explicitly approved, pass the exact `--approve-sha256` from plan plus `--allow-external`. This re-runs trusted Docker verification, creates a fixed digest-named branch and draft PR containing only the known synthetic patch artifact, not application changes or incident logs. It never merges. Branch may remain if a later network step fails; inspect existing branch/PR before retry. Do not create duplicate PRs if already demonstrated.

```powershell
python -m pytest tests/test_v68_backend.py -q
python -m unittest discover -s tests
```

Tests use mocked transport for new AI, Docker and GitHub network paths. Live user-environment verification is separate.
