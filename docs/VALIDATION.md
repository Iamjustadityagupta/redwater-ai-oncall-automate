# Checkout recovery verification

The checks below ran on Linux with Python 3.12, Node.js 24 and a production Next.js build in headless Chromium. The sample counts and elapsed times describe these local runs only.

## Reproducing the reported failures

With the earlier API defaults, a checkout request that omitted the fallback flag stopped before producing a repair when Ollama refused the connection or Gemini returned HTTP 503. Both cases now use the built-in fix. The original provider error remains available in the incident record.

| Browser test | Result | Contract | Checkout errors | Proof |
|---|---|---|---|---|
| Automatic checkout on startup | Recovered | Passed | 50% to 0% | PASS |
| Ollama connection refused on loopback | Recovered | Passed | 50% to 0% | PASS |
| Simulated Gemini HTTP 503 | Recovered | Passed | 50% to 0% | PASS |
| Simulated alternate route outage and cooldown | Recovered | Passed | 50% to 0% | PASS |

The dashboard showed the verified outcome in the status indicator, timeline, results card and notifications. A strict provider test remained blocked without a patch. Its local retry produced a fresh verified incident. Changing the saved canary samples in a temporary test copy invalidated the proof. Recomputing it removed the Recovered label.

## Six controlled services

The offline benchmark ran the same contract and recovery checks for each scenario with local verification.

| Scenario | Seconds | Contract | Recovery | Recomputed proof |
|---|---:|---|---|---|
| bad-dependency-schema | 1.817 | Passed | Recovered | PASS |
| division-zero-crash | 1.897 | Passed | Recovered | PASS |
| memory-cache-leak | 1.959 | Passed | Recovered | PASS |
| null-pointer-deploy | 1.889 | Passed | Recovered | PASS |
| slow-query-regression | 8.238 | Passed | Recovered | PASS |
| wrong-env-config | 1.938 | Passed | Recovered | PASS |

All six recovered in a mean of 2.956 seconds. A separate rollback drill restored the known-good service in 21.833 seconds. Its injected latency failure correctly excluded that run from the recovery average.

## Automated checks

- The Python suite passed 282 tests and 12 subtests. Starlette issued one deprecation warning for its HTTP test client.
- TypeScript checking and the production dashboard build passed.
- The launcher started a single offline incident without contacting a model. Regression tests covered requests without a fallback flag, a real checkout contract, the recorded traffic, independent proof recomputation and refusal of unapproved cloud requests.
- Windows execution, Docker verification, live Gemini inference and generation by a running Ollama model were outside this test environment. The Gemini tests used simulated transport responses. The local checkout and reference services handled real HTTP requests over loopback.

To repeat the automated checks after installation, run the following from the project root on Windows.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m oncall.orchestrator benchmark --provider offline --sandbox local
```
