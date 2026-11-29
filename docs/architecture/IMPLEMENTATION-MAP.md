# Implementation map

| Domain | Connected local runtime | Standalone / reference |
|---|---|---|
| Observability | Original real HTTP probes, metrics and JSONL logs | Collector, signal normalization, trace grouping and OTLP config |
| Incident intelligence | Two-window alert gate, triage severity | Dedup, anomaly, correlation, blast radius, SLO calculation |
| Context intelligence | Read-only bounded evidence, causal hypothesis graph | Topology, diff helpers, timeline, search |
| Agentic intelligence | Deterministic multi-stage investigation, free Gemini/local inference gateway, exact quote validation, ordered failover | Budgeting and tool registry helpers; no LangGraph dependency |
| Workflow control | Original controller, SQLite incident state | Locks, idempotency, approvals, optional Temporal activity |
| Trust and security | Exact fixture policy, kill switch, hash-linked audit | Scoped tokens, RBAC, tenancy helpers, OPA example |
| Remediation | Protected contract, known one-line fixture repair, reviewed proposal path | Config/flag proposals, PR draft, CI helpers |
| Deployment and recovery | Real local candidate/reference service probes and rollback | No production deployment adapters |
| Verification | Correctness, latency, count, time, reference gates; proof manifest | Independent sample recomputation via API; no signed external anchor |
| Learning and memory | SQLite and recorded incident files | Search, retrieval, replay and human feedback helpers |
| Governance and FinOps | Local run duration and report evidence | Cost estimate, quota and budget helper modules |

The two supplied diagrams are stored beside this document. They describe the target architecture, not verified distributed deployment topology. Existing docs and example evidence are archived historical material. `apps/command-center/legacy` is the preserved original UI. The Next.js panels and legacy dashboard now expose provider selection; the original PDF is historical and unchanged.

## V4 repository intelligence addition

- `domains/03-context-intelligence/repository-scanner/repository.py`: bounded local folder, file and ZIP intake; read-only static findings; traceback mapping; SHA-256 source binding; optional Gemini advisory review with exact line validation and review-only diffs.
- `oncall scan` and legacy `/api/repository-scan`: usable CLI and upload interface. New scanner is not exposed through the separate FastAPI/Next.js command center yet.
- Python AST and JSON are parsed locally; JS/TS and dependency checks are heuristic. Other source languages receive inventory and optional sampled AI review. No arbitrary-project execution, autonomous deployment, live GitHub/Kubernetes integration or automatic AI failover is added.
- Carbon is selected in the configuration template; live credentials, billing, model access and real API response compatibility must be verified by the operator.
