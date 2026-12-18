# Local failure injection

Run the full drill with `python -S -m evaluation.chaos` from the repository root. The job injects six faults, a bad patch and a 650 ms candidate delay. The last case must roll back and restore ten correct probes. Inspect the HTML, JSON, Markdown and raw files in `runs/chaos`. CI uses the same command in [recovery-drills.yml](../../.github/workflows/recovery-drills.yml). A failing expectation returns a nonzero exit code. No live cluster or customer traffic is involved.
