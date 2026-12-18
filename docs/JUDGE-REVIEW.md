# AEGIS OMEGA · Review guide

Start with [the seven recorded runs](../DEMO.html). The checkout and rollback cases use the same edit. Both pass the contract and the HTTP replay. Only the normal run passes the canary.

| Review finding | Change in this build | How to inspect it |
|---|---|---|
| Repairs copied the answer | Six bounded syntax rules derive edits from the broken source. They preserve surrounding code and reject ambiguous matches. The healthy service supplies reference traffic and rollback. | `oncall/repair_rules.py` and `test_repair_needs_no_solution_file` |
| Diagnosis credit was assigned | The offline classifier receives HTTP observations without the scenario identity. The grader extracts one cause, requires known evidence IDs, then compares against a separate answer key. | `oncall/diagnosis_grade.py`, `evaluation/diagnosis_labels.json` and the wrong, uncited and ambiguous answer tests |
| A run could succeed without replay | A second process receives the full captured sequence in order. Coverage, status, typed values, p95 and candidate hashes are checked again from sealed records. | `replay-samples.json`, `oncall/replay_gate.py` and the missing, empty, modified and reordered replay tests |
| Coverage claims were too broad | The pitch separates observed scenario outcomes, Python statement coverage, mocks and live integrations. It omits hypothetical human speedups. | [Validation report](VALIDATION.md) and [benchmark](BENCHMARK.md) |
| Generated Python inherited host permissions | A pinned runner treats supported edits as a constrained syntax tree. Local contract, canary and Keploy launch the runner. Only reviewed repository bytes can supply native local service and contract code. Native candidate execution is confined to the Docker verifier. | `oncall/safe_runner.py`, `oncall/catalog_pins.json`, `oncall/docker_worker.py` and the runner rejection tests |
| A draft could open too early | Both the orchestrator and GitHub adapter check recovery. A bound Keploy request log, passing canary, explicit consent, digest approval, fresh verification and a matching remote baseline precede publication. The old checkout-only publisher is preview-only. | `oncall/github_review.py`, `test_replay_logs_and_approval_cannot_be_reused_after_mutation` and the mock GitHub test |

## New evidence

- **Outside the catalog** — A real local Qwen 2.5 Coder 7B call corrected a rounding error in the minimum box count. The generated expression is visible in the [run export](live-local-model.json). The adaptive interpreter rejected unsupported syntax and a separate test suite blocked candidates at each of three gates.
- **Different projects** — The optional-field rule restored five source module ASTs and passed 35 held-out expression checks. See [the source pins, licenses and limitations](../evaluation/oss/README.md).
- **Language** — A concept vector classifier handles common paraphrases offline. A separate local judge can classify evidence-linked reports using a constrained response. The model cannot assign itself a passing result. A deterministic comparison uses the hidden incident key.
- **Evidence and approval** — New runs use HMAC-SHA256. The review screen renders the diff and latency bars, requires a fresh plan and consumes a one-time review token before GitHub publication. Original recordings stay read-only.
- **Live drills** — [Eight outcomes](chaos/index.html) include a failed contract and a delayed candidate that restores the reference. The workflow also writes metrics and raw samples in CI.

## One-minute review

1. Open `DEMO.html` and expand the checkout diff. Only the optional quantity lookup changes.
2. Select **Rollback**. Compare replay latency with canary latency. The candidate passed replay before an injected delay made the canary fail.
3. Run `python -S evaluation/replay.py` to check all seven recordings. This checks recorded samples without starting services.
4. Run `python -m oncall.orchestrator run null-pointer-deploy --sandbox local` to create fresh evidence. Add `--simulate-bad-patch` to exercise rejection. A deliberately blocked run returns a nonzero exit code.

## Boundaries

The catalog, expression interpreter and cross-project mutations have different scopes. The adaptive path accepts one return expression with disjoint, user-provided test partitions. The repository benchmark measures one fault family on five real source modules. It does not run five upstream test suites. The shadow probes repeat five held-out examples. The trusted catalog separately exercises a 20/80 traffic split and rollback.

HMAC verification trusts the local key directory. A user with signing-key access can create new records. For the release, compare the Ed25519 public-key fingerprint with a value received separately. The [operator guide](OPERATOR-GUIDE.md) contains exact commands and the [validation report](VALIDATION.md) separates local measurements, simulated dependencies and remote work.
