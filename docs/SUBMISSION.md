> **Historical V4 or earlier document. Not V5 setup instructions.** Use [FAILOVER-V5.md](FAILOVER-V5.md). Paid providers and old ensemble modes were removed from the executable gateway.

# Nightwatch: AI on-call engineer

## Project description

Nightwatch is a local incident desk for understanding and recovering from service failures.
It brings the error, relevant code change, proposed repair and verification results into one view.
The controlled checkout demonstration generates real HTTP errors and logs, tests a small repair,
and checks the running service again before marking the incident resolved.

## What to show in a demonstration

1. Start the app with `python start.py`. Explain that the first view is a labeled recorded example.
2. Click **Run live demo** to produce fresh evidence. Watch the timeline fill in.
3. Explain the failure: checkout crashes when an optional quantity is omitted.
4. Open **Code change**. The patch restores the default quantity of one.
5. Open **Test results**. The original contract fails before the patch, then eight cases pass.
6. Show **Recovery verification**: thirty candidate requests, 120 reference requests, error/latency/traffic gates and the final decision.
7. Run **Bad patch gets blocked** or **Recovery gate triggers rollback** to show failure handling.
8. Open **Your logs** to import sample text files. This is read-only and does not repair uploaded code.

## Accurate claims

- Actual local HTTP service, request traffic, errors, logs, metrics and test execution.
- Measured local recovery, blocked bad patch, explicit rollback-gate exercise.
- Browser dashboard with incident history, patch/test/evidence views and JSON export.
- Bounded read-only evidence import with basic secret redaction.
- Optional Gemini diagnosis, using server-side credentials and explicit consent for imported files.

The default investigator and repair are predefined for the bundled checkout regression. Optional Gemini integration
has not been live-tested without account credentials. The project is a working controlled prototype, not a general
autonomous production repair platform. Its short recovery observation is not a long-term availability guarantee.

## What remains before a broader submission claim

Connect and evaluate live Gemini diagnosis. Add reviewable model-generated diffs, continuous monitoring,
duplicate-alert handling, durable/resumable orchestration, GitHub PR approval and environment-specific deployment.
Each additional language needs an independent build/test/replay adapter. Do not market text-format support as universal repair.

## Tools and credits

Core application: Python standard library, HTML, CSS and JavaScript. Optional model integration: Google GenAI SDK.
Architecture document generated with ReportLab. Source developed with assistance from OpenAI Codex.
No third-party images, hosted fonts or paid UI assets are required. Use the README for setup and test commands.
