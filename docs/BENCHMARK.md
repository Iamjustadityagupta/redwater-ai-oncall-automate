# Historical seven-run catalog benchmark

The [current eight-drill dashboard](chaos/index.html) contains a separate Windows measurement. The figures below describe the original portable recordings.

- **Generated at:** 2026-12-18T18:09:34.317865+00:00
- **Provider / Sandbox:** `offline` / `auto`
- Cited diagnosis matches 6/6. Missing answers earn zero.
- Successful HTTP replays 6/6
- **Fix contract pass rate:** 6/6 (100.0%)
- **End-to-end resolved:** 6/6
- Mean time across verified recoveries only — 3.213s
- **Rollback safety drill:** `ROLLED_BACK` (rolled_back_cleanly=True)

| Scenario | Category | Service | Status | Contract | Proof Valid | Time (s) | Diagnosis | HTTP replay |
|---|---|---|---|---|---|---:|---|---|
| bad-dependency-schema | dependency-bump | orders | RESOLVED | PASS | PASS | 2.216 | matched | PASS |
| division-zero-crash | division-by-zero | billing | RESOLVED | PASS | PASS | 2.06 | matched | PASS |
| memory-cache-leak | memory-leak | session-cache | RESOLVED | PASS | PASS | 2.215 | matched | PASS |
| null-pointer-deploy | null-pointer | checkout | RESOLVED | PASS | PASS | 2.182 | matched | PASS |
| slow-query-regression | slow-query | catalog | RESOLVED | PASS | PASS | 8.466 | matched | PASS |
| wrong-env-config | wrong-env-var | pricing | RESOLVED | PASS | PASS | 2.138 | matched | PASS |

> Timings cover verified local runs only. Diagnosis matches use a fixed rubric on six known cases.
