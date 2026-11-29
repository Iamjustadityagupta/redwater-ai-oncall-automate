# Judge-style review of Nightwatch

This is an internal technical review against B3, not an independent competition score or certification.

## Verdict

A working controlled recovery prototype with a credible evidence trail. It demonstrates how a repair
is checked and rejected, but cannot yet claim general autonomous on-call engineering.

| B3 requirement | Current evidence | Assessment |
|---|---|---|
| Watches running systems | Actual local HTTP traffic, repeated-error detection, exported counters | Demonstrated locally; continuous external monitoring is missing |
| Finds root cause | Real tracebacks and recent source diff; predefined fixture diagnosis; optional Gemini adapter | Partial. Live model quality and unseen incidents remain unvalidated |
| Proposes or ships a fix | One exact checkout patch passes an enforced file/environment policy | Demonstrated for one known regression; general AI patch proposals missing |
| Proves the fix worked | Protected tests, 20/80 local canary, error/latency/traffic gates and rollback | Demonstrated under explicit short-window demo thresholds |
| Handles uncertainty | INCONCLUSIVE for insufficient evidence; failed gates prevent success | Implemented; automatic observation extension is not implemented |
| Reduces human work | One-click demo runs the workflow and writes evidence | Plausible, but human-time savings have not been measured |
| Safe operation | No execution of imported files; bounded fixture policy; credentials outside worker | Local scope only; no production RBAC, tenant isolation or trusted deployment broker |

## Changes made after reviewing both team diagrams

- Split the repair policy, recovery gates and evidence integrity checks into separate modules.
- Keep the investigator advisory: it cannot approve deployment.
- Check the candidate digest after tests and preserve the protected test contract.
- Replace a simple “requests passed” check with PASS / FAIL / INCONCLUSIVE.
- Observe real end-to-end latency and generated traffic against candidate and reference processes.
- Expose recovery decisions and gate values in the dashboard.
- Add tests for wrong output, latency regression, low traffic, altered evidence and blocked policies.
- Preserve a runnable small repository rather than manufacturing empty enterprise-service directories.

## What to say during submission

“Nightwatch demonstrates the full recovery process on a controlled service: detection, investigation,
bounded repair, independent tests, a local canary and measured recovery. Our next milestone is evaluating
live AI diagnosis and patch proposals against unseen incidents.”

Do not say “repairs all codebases”, “production ready”, “tamper-proof”, or “AI-generated fix” for the
default run. Do not describe the local subprocess as a sandbox or the local policy as human approval.

## Next work, in priority order

1. Configure Gemini locally and test diagnosis on a held-out set with misleading and insufficient evidence.
2. Add continuous authenticated alert ingestion, persistent deduplication and service-level concurrency locks.
3. Add model-generated patch proposals for review; test them with independently maintained regression cases.
4. Account-test Docker isolation and a GitHub PR workflow before adding deployment credentials.
5. Add durable orchestration and production canaries only when deployment targets and SLOs are defined.

Temporal, OPA, Kubernetes, vector search and multiple specialist agents remain architecture options,
not installed or implemented services. Their responsibilities are represented by explicit module boundaries.

## Latest improvement: reviewed generated patches

Implemented an optional Gemini proposal adapter for the bundled checkout service, evidence citation validation, exact-span edits, syntax checks, SHA-256 approval binding, Docker-only regression verification, and a readiness command. Four new offline control tests pass. Live Gemini and Docker execution remain unvalidated locally. The dashboard does not yet expose this new CLI workflow. This does not implement general repository repair or production deployment.
