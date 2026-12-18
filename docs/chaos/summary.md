## AEGIS recovery drills

Run at 2026-12-18 19:17:18 UTC · local workspace

| Injected scenario | Expected | Observed | Replayed | Canary p95 (ms) | Restored | Valid |
|---|---|---|---:|---:|---:|---|
| bad-dependency-schema | RESOLVED | RESOLVED | 20 | 28.628 | 0 | PASS |
| division-zero-crash | RESOLVED | RESOLVED | 20 | 27.901 | 0 | PASS |
| memory-cache-leak | RESOLVED | RESOLVED | 70 | 28.221 | 0 | PASS |
| null-pointer-deploy | RESOLVED | RESOLVED | 20 | 28.741 | 0 | PASS |
| slow-query-regression | RESOLVED | RESOLVED | 20 | 26.701 | 0 | PASS |
| wrong-env-config | RESOLVED | RESOLVED | 20 | 27.169 | 0 | PASS |
| division-zero-crash | ESCALATED | ESCALATED | 0 | — | 0 | PASS |
| null-pointer-deploy | ROLLED_BACK | ROLLED_BACK | 20 | 678.606 | 10 | PASS |

OSS module mutations passed: 5/5.
Synthetic HTTP and AST checks only. Statement coverage is measured in a separate job.
