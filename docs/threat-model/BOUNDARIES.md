# Security boundaries

- Local operator trust only; API uses one bearer token, not SSO, distributed RBAC or multi-tenant authentication. Do not expose it publicly.
- Imported files are bounded and read-only. Redaction is best-effort; externally transmitted evidence needs review and explicit consent.
- Model output is advisory. It cannot invoke arbitrary shell commands or deploy; catalog patches are constrained by an independently derived AST. Adaptive proposals are interpreted with a separate expression allowlist. Native candidate checks require Docker. Containers are defense in depth, not a guarantee against malicious code.
- Offline demo runs only bundled trusted fixture Python, not untrusted uploads. Do not modify fixture source with untrusted code.
- Candidate and reference traffic is synthetic, sequential and local. No production SLO or causal certainty is claimed.
- New manifests require HMAC-SHA256. Keep the key directory separate from exported records. Previously unsigned recordings are pinned for historical review only. Sample recomputation uses recorded times, not a trusted clock or independent telemetry provider.
- Set `AEGIS_DISABLE_REMEDIATION=1` before starting the process to block the local repair. Environment setting is not a remotely managed live emergency stop.
- Reference infrastructure is not applied or validated. No secret values are bundled.

- The reviewed generated-code checker executes candidate code in the same container process as its contract; adversarial candidates could manipulate their own test results. Generated code remains deployment-ineligible. Treat test output as limited functional evidence, never a security certification.
