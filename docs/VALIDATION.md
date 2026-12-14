# Local validation

## Windows rehearsal

The current offline run resolved six of six scenarios in a mean of 13.642 seconds. The separate checkout rollback took 33.072 seconds. All ten restored responses were correct with 16.485 ms p95 latency. The report in [DEMO.html](../DEMO.html) shows the per-run timings and diffs. No live model generated a patch in this run. These are synthetic measurements under local load.

Run `python -S evaluation/replay.py` from the project root for independent sample checks. Run `python evaluation/run_hackathon_benchmark.py` after installing dependencies to repeat the HTTP experiment. Results vary by machine. The original Linux measurements below predate the changes to the proof and diagnosis reporting.

## Earlier Linux baseline

Six controlled failures were run on Linux with the offline provider. Each run exercised a known repair against a local service. The table records elapsed wall time and the checks returned by the benchmark.

| Scenario | Seconds | Outcome | Contract | Proof |
|---|---:|---|---|---|
| bad-dependency-schema | 2.149 | RESOLVED | Pass | Pass |
| division-zero-crash | 1.896 | RESOLVED | Pass | Pass |
| memory-cache-leak | 1.919 | RESOLVED | Pass | Pass |
| null-pointer-deploy | 1.822 | RESOLVED | Pass | Pass |
| slow-query-regression | 8.210 | RESOLVED | Pass | Pass |
| wrong-env-config | 2.489 | RESOLVED | Pass | Pass |

Offline mode supplied each expected cause directly. Mean elapsed time was **3.081 seconds** on this machine. A separate post-deployment fault rolled back cleanly in 21.918 seconds. It is excluded from the mean.

The benchmark's human estimates average 1,000 seconds across six scenarios. The 900-second value belongs to one scenario. No human operators were timed. These results cannot establish a production speedup or an AI model's accuracy.

## Browser checks

Production Next.js build, Node 24 and Chromium on Linux. With port 3000 occupied the launcher opened port 3001. An unpaired tab could not run an incident. The paired tab completed checkout recovery. Changing a saved patch in a temporary run caused the next integrity check to fail.

Windows and macOS launch, live model inference, Docker and external integrations were outside this validation.
