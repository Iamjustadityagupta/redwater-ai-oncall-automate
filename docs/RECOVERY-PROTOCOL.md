# Recovery protocol

## Before a repair

The orchestrator checks the installed catalog against SHA-256 pins, starts a healthy reference and injects a regression into an owned loopback service. The two observation windows contain ten requests each. The cache case includes a fifty-request warmup. The capture stores the payloads, response bodies, HTTP status and elapsed latency. Only synthetic catalog traffic enters this path.

## Repair and diagnosis

The offline diagnosis reads the capture and latency budget. Model diagnosis receives observations, a bounded sample and the parsed handler without fixture comments or a reference diff. Hosted retrieval can rank known incidents. The separate rubric assigns credit to a single matching cause with valid evidence IDs. Unsupported or missing answers earn zero. The denominator includes every benchmark incident.

Offline repair uses one unambiguous source rewrite. Model patches must also fit the supported syntax and independently derived repair. A model outage can trigger an explicitly labeled source rewrite. Unsupported generated code stops for review.

## Gates in order

1. A protected contract must reproduce the original failure with exit 1 and the failure marker. The candidate must return exit 0 and the pass marker.
2. A fresh candidate must handle the complete original HTTP sequence, including warmup. The replay checks its order, expected status, typed field and p95. The replay's candidate digest and proposal digest must match the approved files. Empty or partial captures block progression.
3. If the operator also enabled Keploy, both the CLI result and a matching candidate log are mandatory. Keploy uses a private test set generated on an independent reference. A successful CLI exit without requests cannot authorize anything.
4. A separate canary sends one in five requests to the candidate. Each side must meet the sample and observation thresholds. The reference p95 must meet the scenario budget of 100 ms for catalog lookup or 200 ms for other cases. The candidate limit is the greater of the budget and three times reference p95.
5. The system recomputes the decision from saved evidence, including the approved source, contract receipt, diagnosis, replay trace, canary samples and audit order. The monitor additionally checks two windows against its own target after restoration.

| Decision | Evidence | Outcome |
|---|---|---|
| Pass | At least 30 candidate responses over at least one second, correct outputs, zero server errors and both latency gates within limits | Verified local recovery |
| Fail | Contract or replay failure | Escalate before canary |
| Fail | Candidate regression during the canary | Restore the known reference and check ten recovery probes |
| Inconclusive | Insufficient observations or an unreliable reference | Stop for review |

A GitHub plan is available only after verified recovery. Publication additionally requires a successful bound Keploy run, an exact plan digest, human consent, a fresh contract verification and matching remote source. The code opens only a draft. No branch or repository call occurs during a normal demo.

The pinned local harness interprets the supported handler syntax as data. Unknown code never enters the native local Python runtime. Docker is required for native candidate testing. HMAC-SHA256 authenticates fresh manifests. The underlying key and host remain trusted. The separate adaptive interpreter uses a review-only shadow canary. See [operator controls](OPERATOR-GUIDE.md).
