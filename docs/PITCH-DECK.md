# AEGIS OMEGA

[Open the interactive deck](pitch-deck.html) · [Inspect the evidence](../DEMO.html)

## 1. Did the fix work?

We tested six known service regressions locally and replayed 170 requests across those recoveries. A separate latency drill shows why a passing patch can still need rollback.

## 2. The checkout failure

Ten of twenty requests failed when quantity was missing. One lookup changed to `item.get("quantity", 1)`. The protected contract still rejects explicit zero, negative, boolean and invalid quantities. All twenty original requests then returned the expected totals.

## 3. A score for the cause

Offline diagnosis uses HTTP observations without a scenario ID. A separate rubric compares the cited cause with the expected label. Missing or uncertain answers earn zero. Six of six offline diagnoses matched the known catalog. These data do not measure general AI accuracy.

## 4. A controlled repair

The offline engine reads the broken handler and rewrites one matching syntax pattern. It has no reference file input. It rejects ambiguous or unsupported code. Local verification interprets an approved syntax tree with bounded operations. Native candidate Python requires Docker.

## 5. Why a canary matters

The delayed checkout drill passed its twenty replay requests. We then injected a delay. The canary measured 679.9 ms p95 against a 200 ms gate. The system restored the reference and all ten rollback probes passed.

## 6. Approval comes last

The plan requires verified replay and a passing canary. GitHub publication additionally requires a matching Keploy log, explicit consent, human review of the exact digest, fresh verification and a remote baseline check. The adapter creates a draft only. The tests use local HTTP and mocked external transports.

## 7. Reproduce it

Run `python -S evaluation/replay.py` to verify seven existing bundles, `python evaluation/run_hackathon_benchmark.py` to produce fresh results or `python start.py --recover` to launch checkout.

Review [the live local model export](live-local-model.json), [eight measured recovery drills](chaos/index.html) and [statement coverage](VALIDATION.md). Five independent source-module mutations exercise the optional-field rule. Fresh records use HMAC-SHA256 and the release inventory carries an Ed25519 signature.
