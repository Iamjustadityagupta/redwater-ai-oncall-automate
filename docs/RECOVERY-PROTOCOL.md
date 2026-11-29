# Recovery verification protocol

Nightwatch follows the submitted protocol with explicit local-prototype boundaries.

1. Prepare a candidate in a separate directory and record its digest.
2. Reproduce the original failure and run the protected contract against the candidate.
   Failed tests block deployment. The default local subprocess is not a sandbox; `--docker`
   provides optional restricted container verification, which still needs environment testing.
3. The trusted policy approves only the exact fixture change for local staging. This is a
   predefined local permission, not a production human approval or general credentials broker.
4. Start candidate and known-good reference processes. A local driver sends 20% of generated
   traffic to the candidate and 80% to the reference. No production traffic is routed.
5. Measure response correctness, server/connection errors, p95 end-to-end latency, request count,
   observation duration and throughput. Save raw per-request status/latency samples.
6. Evaluate a three-way gate independently of the investigator.

| Decision | Conditions | Action |
|---|---|---|
| PASS | Protected tests pass; at least 30 candidate requests; at least one second of observation; all results correct; no server errors; latency within limit; reference passes | Declare verified in local staging |
| FAIL | Failed tests, observed wrong results/errors, or excessive p95 latency | Block deployment if tests fail; otherwise abort trial and restore known-good fixture |
| INCONCLUSIVE | Too few requests, too short a window, missing/invalid latency, or unreliable reference | Do not promote; end the local trial and escalate for a longer investigation |

The candidate latency limit is `max(200 ms, 3 * reference p95)`. The reference must independently
meet the 200 ms limit. These thresholds are explicit demo policy, not a generally suitable SLO.
Observed failures take precedence over insufficient samples. No AI confidence score can override these gates.

## Reproduce each branch

```powershell
python -m oncall demo
python -m oncall demo --simulate-bad-patch
python -m oncall demo --latency-fault
python -m oncall demo --insufficient-traffic
python -m oncall demo --simulate-postdeploy-failure
```

Non-success scenarios return exit code 2 intentionally. The latency exercise adds a real 650 ms delay
inside the candidate HTTP service; the low-traffic exercise sends only four candidate requests.
The original post-deployment fault scenario deliberately fails the gate after measurements and labels
that injection. No results are presented as real external-system incidents.

Use the website's scenario selector to run the same branches. **Recovery verification** shows every
gate, its observed value, requirement and outcome. **Test results** exposes the underlying records.

## Evidence and integrity

Each new run includes source snapshots, the protected contract, logs, raw canary samples, test output,
policy decision, recovery gates, hash-linked audit events and `proof-manifest.json`.

```powershell
python -m oncall verify-proof runs/<incident-id>
```

Replace the placeholder with an actual directory. This command checks file hashes and audit consistency;
it does not independently establish causality or authenticate the unsigned manifest. The outcome can be
INCONCLUSIVE while file integrity is valid. These are intentionally different checks.
