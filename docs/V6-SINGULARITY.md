# V6 Singularity — targeted implementation and coverage

This is an incremental upgrade of the supplied V5 Sovereign archive, not a completed general autonomous engineering platform. The original checkout recovery, CLI, authenticated local dashboard and free/local inference routes are preserved. No hosted paid AI provider is active. Free cloud requests still require a non-billed-project attestation and explicit consent; no software can certify Google billing from an API key alone. Local inference is bounded by hardware.

## Windows quick start

Extract into a separate directory. Keep V5 as backup. From the directory containing `start.py`:

```powershell
Copy-Item .env.example .env
notepad .env
python -m oncall doctor --probe-local --resources
python -m oncall demo --provider offline --docker
python -m oncall demo --provider auto --allow-external --docker
python -m oncall scan .\demo\singularity-sample --deep --query divide --output v6-deep.json
python -m oncall scan .\demo\repository-sample --deep --ai --provider local --max-ai-calls 1 --output v6-local-ai.json
python -m oncall telemetry .\demo\singularity-sample\latency.json
python start.py
```

Set Gemini key and `GEMINI_FREE_PROJECT_CONFIRMED=true` only if billing is not linked. Do not copy old paid-provider settings. If using an existing V5 `.env`, retain only permitted settings. `GEMINI_MODEL=gemini-3.5-flash`, `GEMINI_FALLBACK_MODEL=gemini-3.5-flash-lite` are candidates, not guarantees of current access; adjust only to supported free-model allowlist. Old shell variables override `.env`. Clear them if necessary. `ollama pull qwen2.5-coder:7b` is optional and requires Ollama installed. Docker Model Runner is independent of the test sandbox; missing NVIDIA helper does not prevent deterministic analysis. `AEGIS_LOCAL_CONTEXT_SIZE=4096` defaults to a conservative Ollama context; supported range 2048–8192. Docker Model Runner context is controlled on its side. GPU discovery does not verify GPU inference.

For a completed run, substitute its actual directory:

```powershell
python -m oncall verify-proof runs/<incident-id>
python -m oncall recompute-proof runs/<incident-id>
python -m oncall remember runs/<incident-id>
python -m oncall memory
```

`remember` requires a sealed resolved incident and recomputed PASS. It records the manifest SHA-256 and timestamp, not the source, AI diagnosis or credentials. The receipt is unsigned, not proof of authenticity, not retrieval of a trusted repair, and not authority to deploy. Use a trusted local incident directory and database. `--db` overrides the default `incident-memory.sqlite3`.

## Implemented V6 changes

- Opt-in `scan --deep`, `--query` implies deep. Legacy `scan` stays compatible. Dashboard upload performs deep analysis by default. Python AST symbol inventory, package-relative import edges, syntactic imported call candidates, conservative adjacent literal-zero analysis, false-assertion and unreachable-statement rules, evidence range/hash checks, bounded reverse dependency traversal, ranked investigation hypotheses and review plans. Additional findings are separate from the legacy findings array. They are not proof of runtime root cause. Cross-file graph does not resolve dynamic dispatch, namespace/package layouts outside repository-relative paths, rebinding or all Python semantics.
- Bounded process-local FIFO cache of derived AST metadata keyed by content hash. No raw code, AI response or persistent cache is stored. Every scan still reads and runs V5 static checks. Cache benefits repeated scans within one process (e.g. dashboard), not separate CLI invocations. Symbol/path lexical matching is not semantic embedding search.
- AI review prioritizes both legacy and deep findings; existing quote checks retained. Combined candidate bundle groups multiple validated replacements across files, rejects conflicting same-line edits and stale hashes, parses combined Python/JSON candidates, generates review-only diffs. No arbitrary target file writes or executions; syntax pass is not semantic or test pass. Original checkout fixture patch policy is unchanged.
- Process-local cooldown for real HTTP 429 (60 seconds), 502/503/504 and transport/JSON failures (20 seconds), plus route-start budget of 180 seconds. This is not a hard end-to-end deadline; socket timeouts and current attempt may extend it. Existing distinct-route attempts, credential-error skip, explicit cloud consent, one concurrent inference and deterministic fallback preserved. No paid fallback and no persistent circuit breaker.
- Read-only resource metadata (`doctor --resources`) via fixed `nvidia-smi` and Docker info commands; recommended context based on reported free VRAM, no automatic GPU scheduler or remote infrastructure writes. Docker CLI respects its selected context.
- Local numeric telemetry anomaly command using median/MAD. This is retrospective classification, not predictive forecasting or monitoring daemon.
- SQLite recovery receipt memory and retrieval. Independent proof and gate recalculation required before insert. No ML training, trusted repair retrieval or automatic policy changes.
- Legacy dashboard renders additional findings, review plans, graph edges, lexical search and combined diff review with textContent. Existing Next.js UI remains unchanged.

## 15-engine coverage matrix

| Engine | Status | Actual implementation / remaining scope |
|---|---|---|
| Deep repository intelligence | Partial, new | Python AST and static cross-file map; no full CFG/DFG/type system or multi-language semantic parsers |
| Multi-agent reasoning | Partial | Existing incident agents plus deterministic cartography/dependency/investigation/planning/evidence stages; no new independent LLM agent swarm |
| Adaptive routing | Partial, new | Transient cooldowns, bounded start budget, configurable context; no learned task classifier or persistent route health |
| Causal root cause | Partial, new | Import/call candidates and reverse impact ranking; no proven runtime causal graph |
| Semantic code intelligence | Partial, new | Lexical symbol/path search; no vector embeddings, semantic RAG or FAISS |
| Advanced bug detection | Partial, new | Three new Python AST rules; V5 checks preserved; no general concurrency/memory leak or full language analysis |
| Autonomous patch intelligence | Partial, new | Combined review-only multi-file diffs with stale/conflict/parse checks; no arbitrary automatic repair or generated test execution |
| Independent verification | Preserved and extended | Existing fixture protected tests, hash chain and recovery recomputation; additional finding range/hash check; no production attestation |
| Persistent learning | Partial, new | SQLite verified receipts; no semantic retrieval or model learning |
| Predictive incidents | Partial, new | Offline historical anomaly comparison, no forecast |
| Continuous self-healing | Existing fixture only | Controlled local synthetic demo; no continuous real infrastructure daemon |
| Enterprise security | Partial | V5 bounded ingestion, local endpoints, redaction and policy preserved; extra deep-analysis exclusions and patch conflict handling; no enterprise security certification |
| GPU optimization | Partial, new | Resource metadata, context bounds, single inference slot; live GPU, adaptive unloading and CPU fallback not validated |
| Real infrastructure intelligence | Partial | Docker read-only resource probe plus inherited adapters; no new live GitHub, GitLab or Kubernetes integration |
| Advanced command center | Partial, new | Existing legacy UI integrated with deep report, query and combined patch review; Next.js build/UI redesign not completed |

## Nine-phase delivery

1. Foundation: inspected V5, ran baseline tests, preserved free/local routing, added cooldown/context controls.
2. Deep code intelligence: implemented bounded Python AST graph, additional rules and cache; other languages retain existing coverage.
3. Agentic intelligence: deterministic multi-stage analysis and evidence checks; independent model-agent collaboration deferred.
4. Semantic memory: local receipt storage and lexical lookup implemented; embeddings and incident semantic retrieval deferred.
5. Repair: combined review-only patch bundles; original protected fixture pipeline preserved; arbitrary repository repair deferred.
6. Infrastructure: added fixed read-only Docker/NVIDIA resource probes; remote integrations deferred.
7. Security/performance: secret-aware analysis exclusion, conflict/stale checks, cache; no full security audit or hostile workload certification.
8. Command center: legacy dashboard upgraded; Next.js enhancements deferred.
9. Evaluation: baseline, regression and focused tests, local fixture/proof/receipt smoke test and synthetic benchmark. Live cloud, local LLM, CUDA, Docker sandbox, Kubernetes and Next.js production build unavailable or not run here.

## Threat boundaries

The scanner never imports or runs uploaded code. Static findings, hypotheses and patches are advisory. Secret detection is heuristic; do not upload confidential material if inappropriate. The in-process cache holds derived names and analysis metadata; local dashboard is single-operator only. Do not expose the dashboard to the network. Existing archive bounds apply (1,000 supported files, 20 MiB ZIP, 12 MiB total source, 256 KiB/file). Deep report caps symbols and edges; results can be incomplete. Keep scan targets static during intake. Local model servers are trusted local processes; a loopback endpoint alone cannot prove they do not forward data externally. Disable Ollama cloud functionality and use downloaded local models. No 100% detection, production self-healing, unlimited physical compute, or 10,000× performance is claimed.
