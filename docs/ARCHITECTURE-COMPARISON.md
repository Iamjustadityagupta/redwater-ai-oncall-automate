# Nightwatch: team design review

## Decision

Keep Nightwatch as the project name. Adopt the team's separation of evidence, investigation,
trusted action control and independent recovery verification. Keep one runnable Python application
with clear modules for now, rather than creating dozens of empty service directories.

The submitted diagram is a useful target architecture. Its directory tree describes a much broader
platform than our current controlled prototype. The implementation below deliberately distinguishes
working features from planned integrations.

| Area | Existing Nightwatch | Team proposal | Decision |
|---|---|---|---|
| Input | Manual context, paste/upload, real demo logs | OTel, metrics, logs, deployment events | Keep manual intake; add one real alert integration next |
| Investigation | Known rule, optional Gemini diagnosis | Several specialist agents and evidence critic | Keep one model adapter; do not mistake agent agreement for proof |
| Context | Logs, source, deployment diff | Runbooks, history and dependency graph | Retain evidence IDs; add runbook/history retrieval when scenarios justify it |
| Workflow | Python stages, SQLite snapshots | Temporal, locks, idempotency | Preserve stages; persistent snapshots are not crash-resumable execution. Temporal remains future work |
| Policy | Tests before deployment | OPA and approval coordinator | Implement a small explicit policy now; no OPA integration claimed |
| Credentials | Sanitized local subprocess environment | Scoped credential broker | Keep model and worker away from deploy credentials; external broker deferred |
| Repair | One predefined fixture patch | Code/config/runbook fixes | Keep bounded repair; model-generated patches are proposal-only future work |
| Recovery | Thirty correct responses, rollback exercise | Canary, SLO and regression gates | Implemented three-way gates and 20/80 synthetic local canary; production traffic and SLO integration deferred |
| Audit | Incident JSON, logs, report | Evidence report and audit trail | Add hash-linked events and independently verifiable evidence manifest |
| UI | Working browser dashboard | Next.js command center | Retain current UI and requested navy/indigo/cyan design. Framework migration is not needed for these controls |
| Infrastructure | Local Python, SQLite, optional Docker | Kubernetes, Redis, Postgres, event bus, vector store | Defer until deployment scale and operational requirements are known |

## Implemented in this revision

1. **Repair policy:** only the exact known checkout change may deploy, only to local staging.
   The candidate digest is checked again after tests. Changes to other files or environments are rejected.
   This decision comes from application code, never from a model's confidence or text.
2. **Independent recovery gate:** records whether tests passed, enough requests ran, every response had
   the correct result, no server errors occurred, and an observation window was recorded.
3. **Audit trail:** each incident event links to the preceding event with a SHA-256 hash.
4. **Evidence manifest:** records hashes for the incident, audit trail, source snapshots, patch and logs.
   `python -m oncall verify-proof runs/<incident-id>` checks saved files without rerunning the repair.
5. **UI proof view:** exposes the policy decision and recovery checks with the existing test results.

These are integrated into the actual controlled workflow and covered by tests. They are not empty placeholders.
New run inventories and their contents are authenticated by HMAC-SHA256. The operator must protect the key. Historical recordings remain unsigned and have pinned manifests. See [operator controls](OPERATOR-GUIDE.md).

## Current flow

```text
Context + logs + code changes
          |
          v
Evidence bundle -> investigator -> controlled candidate
                                       |
                                       v
                             protected regression tests
                                       |
                                       v
                            exact-change policy + digest
                                       |
                                       v
                              local staging deployment
                                       |
                                       v
                          independent recovery measurement
                               /                   \
                            pass                 fail/unclear
                             |                       |
                          resolve             rollback/escalate
                               \                   /
                                audit + evidence manifest
```

## Next priorities

1. Account-test Gemini diagnosis and evaluate it on several unseen incidents.
2. Add one authenticated alert endpoint with persistent deduplication and a per-service lock.
3. Add model-generated patch proposals, file policies and human review before execution.
4. Add a second supported service with independent tests and an isolated execution adapter.
5. Only then choose a durable workflow service, external policy engine and deployment integrations.

Production approvals, true canary traffic routing, automatic topology discovery, tenant isolation,
GitHub PR automation and Kubernetes operations remain unimplemented. No new external services or accounts
are required for this revision.
