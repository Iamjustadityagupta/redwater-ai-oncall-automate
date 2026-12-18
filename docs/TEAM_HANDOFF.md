# Team handoff

## First meeting

1. Everyone extracts the ZIP, runs `python -m oncall demo` and opens the generated report.
2. Show the active mode and source of the edit. The offline benchmark uses source rewrites.
3. Review `repair.diff`, `failure.jsonl`, before/after test output and recovery request counts.
4. Run both failure-path commands. Confirm that a bad patch cannot deploy and a failed recovery gate rolls back.
5. Decide one additional incident scenario, deployment environment and available model quota.

## Suggested ownership (combine roles for a smaller team)

| Owner | Primary work | Acceptance criterion |
|---|---|---|
| Application / observability | Second service, traffic and Alertmanager webhook | A real service failure creates one durable incident, repeated alerts deduplicate |
| AI / evidence | Gemini account test, evidence filtering, validated diagnosis, proposal-only patch generation | Evidence citations resolve; unknown causes and invalid output escalate |
| Verification / deployment | Per-language adapters, hardened execution, approval and rollback | Independent replay fails before and succeeds after; protected tests cannot be edited |
| UI / integration | Authenticated dashboard, incident timeline and GitHub PR integration | Reviewers see exact diff, checks and observed recovery; changes have approval records |

## Milestones

M0 (included): controlled checkout incident, real logs and traffic, deterministic fix, tests, report, rollback exercise.

M1: Run optional Gemini diagnosis against synthetic data with your own account; record SDK/model version and quota.

M2: Continuous monitoring, webhook validation, deduplication, per-service lock and resumable state in LangGraph.
Store attempts and deadlines; do not let restarts re-deploy a completed operation.

M3: AI proposes a unified diff against an immutable commit. Check path allowlists, reject test/policy edits,
limit patch size, require independent regression tests. Do not pass a patch directly to a shell.

M4: Verify proposals in a reviewed isolated worker, create GitHub PRs, deploy only approved artifacts.
Separate diagnosis permissions from write/deploy credentials. Retain immutable artifact digests.

M5: Add adapters one at a time: Python/pytest, JavaScript or TypeScript/npm tests, Java/Maven,
Go/go test. Each requires language-specific dependency preparation and replay/deployment rules.

## Completion criteria for the broader system

- Trace an incident from alert to evidence, diagnosis, candidate, tests, deployment and recovery.
- Report uncertainty and escalate when causality is not established.
- Prove behavior on held-out regressions, not only the three rehearsed examples.
- On model timeout/quota failure, unsupported language, failed test or unhealthy deployment, take a documented fallback.
- Measure error rate and latency over a meaningful traffic window, not just one health check.
- Record a source digest, protected-test results, deployment digest and observed metrics.
- Do not claim support for “all files” means support for “all software failures.”

## Known constraints

This is a single-machine demo, not a production service. There is no background daemon, cross-run alert deduplication,
production authentication, remote Git operations, or guaranteed crash cleanup. The port selection has a small bind race;
the readiness check fails closed on startup errors. The service handles a narrow checkout contract and is not a general ecommerce API.
Model citations are checked for valid IDs, not factual truth. Generic text ingestion is not comprehensive secret detection.

Do not include real keys or customer data in the team ZIP. Sample logs are synthetic; generated run logs are real demo observations.
