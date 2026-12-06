# AEGIS OMEGA — Demo Video Production Script (2:30)

**Goal:** Showcase the working AEGIS OMEGA Command Center end-to-end—from fault injection and live observability to AI investigation, exact-digest approval, and SHA-256 recovery proof.

---

## Pre-Recording Setup
1. Start the Command Center (`cd apps/command-center && npm run dev`) and open `http://127.0.0.1:3000` (use the connected `python -m apps.public-api.serve` for measured results; standalone Demo Mode is illustrative only).
2. Set browser zoom to `100%` at `1440×900` resolution.

---

## Scene-by-Scene Script

### Scene 1 — Command Center Overview (0:00 – 0:25)
- **Visual:** Show the `Incident Command Center` dark UI (`System health: Healthy`, `Active incidents: 01`, `P95 latency: 42 ms`, `Recovery rate: 100%`, `Live error rate` chart, `Incident timeline`, and `AI Investigation — INC-001` diff card).
- **Voiceover:** *"Meet AEGIS OMEGA, an evidence-first AI on-call engineer. Unlike risky autonomous agents, AEGIS never gets direct shell or merge access—every fix must pass independent contracts and canary recovery gates."*

### Scene 2 — Trigger a Live Fault (0:25 – 0:55)
- **Action:** Click **Run Incident** in the top bar → select `wrong-env-config (pricing)` (or `null-pointer-deploy (checkout)`) → click **Break Production & Run**.
- **Visual:** Show the status indicator flip to `Investigating`, toast notifications popping in for each stage (`Detected`, `Investigated`, `Patch generated`, `Verified`, `Recovered`), and the timeline dots turning emerald green.
- **Voiceover:** *"When we inject a fault, the 2-window detector catches the error spike, collects redacted evidence, and runs AI root-cause investigation—while live notifications keep engineers informed."*

### Scene 3 — Live Observability & Root Cause Graph (0:55 – 1:25)
- **Action:** Click **Live Observability** in the sidebar, then **Root Cause Graph**, then **AI Investigation**.
- **Visual:** Highlight the Baseline vs. Failure vs. Canary latency/error comparison and the causal evidence graph linking log/trace observations to the hypothesis.
- **Voiceover:** *"In Live Observability and Root Cause Graph, engineers can inspect exact before-and-after metrics and see how every AI hypothesis is grounded in verbatim evidence."*

### Scene 4 — Repair Viewer & Exact-Digest Approvals (1:25 – 2:00)
- **Action:** Click **Remediation**, toggle **Original vs Fixed** view, then click **Approvals**.
- **Visual:** Show the side-by-side code comparison, SHA-256 approval digest, and Draft PR authorization checkbox.
- **Voiceover:** *"In Remediation, we compare the original and fixed code side-by-side. Before any GitHub Draft PR is opened, a human approves the exact SHA-256 digest—never auto-merging."*

### Scene 5 — Recovery Proof & Closing (2:00 – 2:30)
- **Action:** Click **Recovery Proof**, click **Recompute & Verify Proof**, and open the **Notifications** bell.
- **Visual:** Show all 4 canary gates passing (`PASS`), SHA-256 manifest verification, and the Slack/n8n status summary.
- **Voiceover:** *"Finally, Recovery Proof recomputes the canary telemetry from raw samples to evaluate the recorded canary recovery gates. The earlier controlled offline fixture benchmark recorded a roughly 12-second mean; it is not a production or AI-generated repair speed claim."*
