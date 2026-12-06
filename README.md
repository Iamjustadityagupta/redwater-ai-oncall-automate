# AEGIS OMEGA — Evidence-First AI On-Call Engineer

AEGIS detects production-style failures, collects and redacts evidence, investigates root causes with local or free-tier AI failover, generates bounded patches, proves the fix via independent contract tests and a 20%/80% canary with auto-rollback, and seals a verifiable SHA-256 recovery proof before notifying Slack/n8n or opening a Draft PR.

> **Safety boundary:** AEGIS is a controlled local reliability platform. Models have zero shell or merge authority—patches must pass independent verification contracts, exact SHA-256 approval digests, and canary recovery gates before promotion.

---

## Architecture

```mermaid
flowchart LR
    A["Fault Injection (6 Seeded Incidents)"] --> B["2-Window Error & Latency Detector"]
    B --> C["Evidence Collector + Redaction"]
    C --> D["AI Gateway (Gemini / Ollama / Docker Model / Offline)"]
    C -. "Opt-in Public Query" .-> O["Olostep Knowledge API"]
    D --> E["Bounded Patch Proposal (generic-python-v1)"]
    E --> F["Independent Contract + Keploy Replay Gate"]
    F -- "Fail" --> X["ESCALATED (Blocked)"]
    F -- "Pass" --> G["Exact-Digest Draft PR (GitHub)"]
    G --> H["20% Candidate / 80% Reference Canary"]
    H -- "Gate Fail" --> R["Auto-Rollback (ROLLED_BACK)"]
    H -- "Gate Pass" --> S["Sealed SHA-256 Proof + Recompute (RESOLVED)"]
    S --> N["n8n Header-Auth Webhook -> Slack Summary"]
```

---

## Quick Start (Windows PowerShell / Linux / macOS)

### 1. Python Setup & Unit Tests
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-api.txt httpx
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

### 2. Run the Command Center UI (Standalone Demo Mode or Full-Stack)

**Frontend Standalone (No Backend Required — Built-in Demo Mode):**
```powershell
cd apps/command-center
npm ci
npm run dev
```
Open `http://127.0.0.1:3000`. The dashboard boots immediately in **Demo Mode** with `INC-001`, interactive scenario simulation (`Run Incident` → `Break Production & Run`), simulated notifications, Original vs. Fixed repair diff viewer, and an illustrative proof preview. Demo mode does not verify SHA-256 manifests or publish external actions.

**Full-Stack Mode (FastAPI + Next.js):**
Terminal 1 (repository root):
```powershell
.\.venv\Scripts\python.exe -m apps.public-api.serve
```
Copy the printed local bearer token, open `http://127.0.0.1:3000`, click **Run Incident**, paste the token into **Local API Bearer Token**, and click **Break Production & Run** or **Run Benchmark**.

*(Legacy zero-dependency dashboard remains available via `python start.py` at `http://127.0.0.1:8765`.)*

### Submission & Demo Materials
- **Pitch Deck:** [docs/PITCH-DECK.md](docs/PITCH-DECK.md) & interactive slides `docs/pitch-deck.html`
- **Demo Video Script:** [docs/DEMO-VIDEO-SCRIPT.md](docs/DEMO-VIDEO-SCRIPT.md)
- **Linux CI Workflow:** [.github/workflows/ci.yml](.github/workflows/ci.yml)

### 3. Unified Single-Incident CLI & Phase 4 Benchmark
```powershell
# List all 6 seeded scenarios
python -m oncall.orchestrator list

# Trigger a single fault and emit an alert payload
python -m oncall.orchestrator break wrong-env-config

# Run one incident end-to-end (offline deterministic or live local AI)
python -m oncall.orchestrator run null-pointer-deploy --provider offline --sandbox auto
python -m oncall.orchestrator run slow-query-regression --provider ollama --sandbox docker

# Simulate a post-deploy regression to exercise auto-rollback
python -m oncall.orchestrator run null-pointer-deploy --simulate-rollback

# Run all 6 seeded scenarios + rollback safety drill (writes runs/benchmark-latest.json & .md)
python evaluation/run_hackathon_benchmark.py
```

---

## Measured Phase 4 Benchmark (Local `offline` Mode, Non-Docker Subprocess Verification)

Measured locally via `python evaluation/run_hackathon_benchmark.py` (`provider="offline"`, `sandbox="auto"`):

| Scenario | Failure Mode | Service | Outcome | Contract | Proof Integrity | Agent Time | Assumed Human Baseline |
|---|---|---|---|---|---|---:|---:|
| `null-pointer-deploy` | Missing key (`KeyError`) | `checkout` | `RESOLVED` | PASS | PASS | 10.86s | 900s |
| `wrong-env-config` | Unparsed env string (`TypeError`) | `pricing` | `RESOLVED` | PASS | PASS | 11.06s | 720s |
| `slow-query-regression` | N+1 unindexed scan (SLO breach) | `catalog` | `RESOLVED` | PASS | PASS | 16.78s | 1200s |
| `division-zero-crash` | Empty-batch `ZeroDivisionError` | `billing` | `RESOLVED` | PASS | PASS | 10.94s | 600s |
| `bad-dependency-schema` | Upstream `{cents}` payload bump | `orders` | `RESOLVED` | PASS | PASS | 11.09s | 1080s |
| `memory-cache-leak` | Unbounded cache growth (`MemoryError`) | `session-cache` | `RESOLVED` | PASS | PASS | 11.28s | 1500s |
| `null-pointer-deploy` *(drill)* | Injected post-deploy latency fault | `checkout` | `ROLLED_BACK` | PASS | PASS | 32.55s | — |

- **Resolved end-to-end:** `6/6` (`100.0%` contract pass rate in controlled local benchmark)
- **Mean local MTTR:** `12.0s` (vs. `1000.0s` assumed human baseline)
- **Safety rollback drill:** `ROLLED_BACK` cleanly restored known-good service

---

## Integrations & Sponsor Tools

- **GitHub Draft PR (`oncall/github_review.py`):** Supports both the synthetic checkout patch (`plan`/`publish`) and generalized `generic-python-v1` patches (`plan_generic`/`publish_generic`) with `--approve-sha256` + `--allow-external`. Never auto-merges.
- **Keploy (`oncall/hackdays.py`):** Operator-consented replay wrapper (`keploy_replay`) integrated into the orchestrator's verification stage.
- **Olostep (`oncall/hackdays.py`):** Opt-in public documentation lookup (`--allow-external` + `AEGIS_OLOSTEP_CREDITS_CONFIRMED=true`); kept separate from raw evidence.
- **n8n + Slack (`integrations/hackdays/n8n-workflow.example.json`, `integrations/slack/adapter.py`):** Inactive Header-Auth (`X-Aegis-Token`) workflow template forwarding terminal incident summaries to `#oncall-incidents`, with run-ID deduplication in `oncall.hackdays.notification`.
- **MCP & Bitsbee (`oncall/hackdays_mcp.py`, `integrations/hackdays/vscode-mcp.example.json`):** Read-only local stdio MCP server exposing `incident_summary`.

See [docs/HACKDAYS-INTEGRATIONS.md](docs/HACKDAYS-INTEGRATIONS.md), [docs/V68-BACKEND.md](docs/V68-BACKEND.md), and [docs/V69-BACKEND.md](docs/V69-BACKEND.md) for detailed configuration and security boundaries.
