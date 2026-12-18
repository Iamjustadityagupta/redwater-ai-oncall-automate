# AEGIS OMEGA · Project summary

AEGIS OMEGA is an on-call engineering prototype for investigating service failures and testing bounded repairs. It captures real loopback requests on synthetic services, proposes a source change, runs a protected contract, replays the original sequence and evaluates a 20% candidate canary. It restores a reference service when the canary regresses.

The six demonstration services cover optional input handling, configuration parsing, empty batches, dependency schema changes, cache capacity and repeated lookup latency. Diagnosis and repair receive separate evaluation. Model integrations support evidence-linked proposals with bounded execution and explicit operator controls.

The [incident explorer](../DEMO.html) includes six recorded recoveries and a separate rollback. The [interactive pitch](pitch-deck.html) explains the workflow. The [review guide](JUDGE-REVIEW.md) maps each original finding to its implementation. The [validation record](VALIDATION.md) lists executed tests, limits and the status of live integrations.

Run `python start.py --recover` to open a fresh checkout incident. Use `python -S evaluation/replay.py` to inspect recorded samples without installing the dashboard.

The [current operator guide](OPERATOR-GUIDE.md) shows how to reproduce a separate local Qwen expression repair. The [fault-injection dashboard](chaos/index.html) covers eight Windows drills and five source-module mutations. See the [release verification record](VALIDATION.md) for coverage, skips and integration boundaries.
