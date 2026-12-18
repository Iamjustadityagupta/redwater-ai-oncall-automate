# Release verification | 19 December 2026

The Windows run covered the upgraded source. The [seven original recordings](../DEMO.html) remain available separately. Their original timings and results refer only to the earlier build.

## Docker CI follow-up

[GitHub Actions job 155433912600](https://github.com/Iamjustadityagupta/redwater-ai-oncall-automate/actions/runs/50381146338/job/155433912600) built the non-root Docker verifier and checked all six generated repairs. Every baseline failed the protected contract and every candidate passed. The checked-in results contain the actual job execution IDs, image digest, source commit, run ID and proposal digests. The API repeats the local contract before issuing replay traffic. The earlier Windows measurements below predate this follow-up.

## Measured locally

| Check | Result | Evidence |
|---|---|---|
| Python test suite | 397 passed, 0 failed, 2 skipped. Pytest separately reported 12 passing subtests. | [Five test groups](pytest.log) |
| Statement coverage | 5,186 of 6,911 Python statements across 179 files, or 75.0%. | [Coverage JSON](python-coverage.json) |
| Live fault injection | All eight drills had the expected outcome. Six seeded services recovered. The ineffective edit stopped at the contract. The delayed canary rolled back and ten restoration probes passed. | [HTML results](chaos/index.html) and [metrics](chaos/metrics.json) |
| Captured traffic | 170 replays across the six recoveries, plus 20 before the delayed rollback. No replay followed the failed contract. | [Drill summary](chaos/summary.md) |
| Offline grading | Six of six known diagnoses matched the answer key in the six successful drills. | [Labels](../evaluation/diagnosis_labels.json) |
| Local model | One real Qwen 2.5 Coder 7B repair outside the six catalog rules. Two of four contract cases failed before repair. All four passed afterward, as did three replay inputs and 30 shadow probes. A separate paraphrase was classified correctly by the structured judge. | [Model export](live-local-model.json) |
| Cross-project mutation | Five independently pinned source modules, 35 held-out lookup checks and five restored module ASTs. | [Projects and method](../evaluation/oss/README.md) |
| Dashboard | TypeScript check and Next.js production build passed. Server-side rendering of seven historical reviews confirmed both publication controls were disabled. | [Build and rendering record](dashboard-validation.txt) |
| PR review | Operator API rejects a missing token, changed repository or reused approval. A controlled Keploy transport and mocked GitHub API exercise publication logic. | [Review tests](../tests/test_adaptive_release.py) and [publication tests](../tests/test_orchestrator_v7.py) |

## Reading the results

Tests ran on Windows with Python 3.15.2, pytest 9.2.0, coverage.py 7.18.0 and Next.js 15.5.29. Tests were split into five non-overlapping groups covering all Python test modules, then combined using coverage.py. Two symlink tests were skipped because the account could not create symlinks. The files and reasons appear in the log. An earlier test assumed auto mode always queried the provider. It was updated to check the deterministic first choice, provider outage on a rule miss and propagation of storage errors. The figures above come from the subsequent complete grouped run.

The coverage configuration counts Python statements in six source trees. It excludes tests, uninstrumented subprocesses, TypeScript, CI configuration and external platforms. Replay counts and scenario success are separate measurements. Shadow probes repeat five distinct inputs six times. The package records one successful new model repair and one semantic example. Neither gives a general accuracy estimate. A new model run can differ and must pass all gates again.

Fresh local runs authenticate their inventories with a rotatable HMAC key. The exported dashboard and model JSON are snapshots covered by the signed release inventory. They contain no private verification secret. The workflow for remote Actions is included. The local run did not push a workflow, invoke a hosted runner, run a Docker container or the actual Keploy CLI, contact Gemini, create a remote PR, or deploy a service. The older browser-checks JSON describes the previous build. This release exercised the new panel through server-side rendering and API tests.

Use the [operator guide](OPERATOR-GUIDE.md) to reproduce these results, verify the signature and review the limits of each execution path.
