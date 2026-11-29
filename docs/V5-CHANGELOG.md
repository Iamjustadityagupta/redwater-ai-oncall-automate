# Targeted V5 change set
- Replaced hosted paid-provider gateway with Gemini primary/alternate, Ollama and Docker Model Runner adapters; direct mode is strict and auto/local modes degrade to evidence rule or escalation.
- Removed paid provider CLI choices, API schemas, dashboard selectors, SDK requirements and environment configuration. Old key names are still used exclusively to redact inherited secret values if present. Historical documents/samples remain for provenance; they are not active adapters.
- Added explicit non-billed-project attestation and cloud source-sharing consent; no automatic paid tier.
- Bound local endpoints to loopback, disabled proxy use and redirects, serialized inference, validated strict JSON and citations, added bounded local evidence prefixes.
- Preserved fixture test, policy, canary and recovery gates. Model output cannot execute commands or select an arbitrary patch.
- Connected repository review to ordered failover with static-only degradation; patch proposals remain review-only.
- Updated doctor with optional local inventory checks and added provider routing tests. Retired obsolete paid-specific gateway tests and updated provider contract tests.
- Actual tests: 95 full-suite passes, then one new targeted repository fallback test passed. See V5-TEST-RESULTS.txt. Local fixture and proof verified without Docker; live Gemini, local model generation and GPU/Docker isolation require user-side validation.
