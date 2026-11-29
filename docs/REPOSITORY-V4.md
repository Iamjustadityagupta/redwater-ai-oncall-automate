> **Historical V4 or earlier document. Not V5 setup instructions.** Use [FAILOVER-V5.md](FAILOVER-V5.md). Paid providers and old ensemble modes were removed from the executable gateway.

# Aegis Omega V4 — Repository Intelligence / Gemini Carbon Edition

V4 preserves the V3 fixture incident workflow and adds read-only repository scanning. Python 3.10+; no third-party package required for legacy dashboard or scanner. Existing V3 optional providers remain intact; configure only Gemini for this edition.

## Windows quick start

Extract the ZIP into its own directory. Open PowerShell in the directory containing `start.py`.

```powershell
Copy-Item .env.example .env
notepad .env
```

Historical V4 guide: use the current V6 free/local configuration in `V6-SINGULARITY.md` instead. No API key included. The scanner works offline without any key.

```powershell
python -m oncall doctor
python start.py
```

Open http://127.0.0.1:8765 and select **Bug scanner**. Choose a ZIP or source file. Scan without AI first. Optional Gemini review requires explicit authorization to transfer code. A single dashboard call selects at most 3 source windows; CLI supports up to 4 calls. Download JSON for details and candidate diffs. The repository scan never applies a patch.

## CLI examples

```powershell
python -m oncall scan .\demo\repository-sample --output first-scan.json
python -m oncall scan "C:\path\project.zip" --output static-scan.json
python -m oncall scan "C:\path\project" --ai --allow-external --max-ai-calls 2 --output ai-scan.json
python -m oncall demo --provider gemini --allow-external
```

Each output filename must be new. The CLI reads local folders, individual source files, or ZIPs. To analyze a GitHub repo, download its source ZIP through GitHub (or use an authorized local checkout) and scan that copy. No authenticated live GitHub connector is implemented by this revision. No dependency installation, build, shell or test execution is performed against untrusted repositories. Existing bundled fixture demo still uses its own existing tests, policy and canary gates.

## Design

`oncall scan` and `/api/repository-scan` call `domains/03-context-intelligence/repository-scanner/repository.py`. Snapshot intake applies archive path checks, file and byte budgets, symlink exclusions and basic sensitive-name filters. SHA-256 hashes bind findings to source bytes. Static checks identify exact lines for Python syntax and selected AST patterns, invalid JSON, possible secrets, selected JS/TS regex patterns and unpinned requirements. Traceback frames match only unique local paths. Other supported file types are inventoried and may be sampled by AI; no full language parser is provided.

Gemini reviews up to three 80-line windows per call, prioritizing static findings and sampling other code. Secret-like files are excluded from AI transfer; this is heuristic, not DLP. Source and model text are untrusted. Exact source quotations and file/line coordinates must validate before findings are accepted. Replacement is a single source line (may contain newlines), with Python/JSON parse checks and unified diff. Separate proposals are independent, not combined. Parse success does not imply semantic correctness, test success, or security. Review diffs before applying manually. The original bytes remain unchanged. Model errors retain static results for in-flight calls; missing configuration must be corrected before starting external review. No silent fallback or paid retry. New scanner transport requests up to 8192 output tokens and a 180-second socket timeout; not a total wall-clock limit. Calls share the existing AI gateway semaphore. Provider response is capped at 512 KB.

## Limits and trust boundaries

ZIP ≤20 MiB, 5,000 archive entries, 100 MiB declared expansion, 1,000 scanned files, 256 KiB per file, 12 MiB aggregate read, up to 500 reported static findings. Local directories are assumed stable during scan; not safe against a concurrent privileged writer. Skip counts are entries, not all descendants of excluded folders. Static analysis is heuristic except parser errors and narrow literal cases. Exact citations do not establish causal correctness. No finding does not prove code safe. Browser upload supports ZIP or one file; CLI supports full folder. Full project semantic reasoning, dynamic analysis of arbitrary projects, automatic patch deployment, real GitHub/Kubernetes integration and failover remain future work. No quantitative improvement factor is claimed.

Run `python -m unittest discover -s tests -p test_repository_scan.py -v` for scanner regression tests. See validation logs for actual tests run during packaging. The bundled Architecture.pdf describes the earlier fixture system; this document describes the V4 addition.
