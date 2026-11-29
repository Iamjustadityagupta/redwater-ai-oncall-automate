"""Small explicit policy boundary for the controlled repair worker."""
from dataclasses import asdict, dataclass
import hashlib
import math


@dataclass(frozen=True)
class RepairDecision:
    allowed: bool
    reason: str
    policy: str = "controlled-checkout-v1"
    environment: str = "local-staging"

    def to_dict(self):
        return asdict(self)


def evaluate_repair(original, candidate, expected_digest, old_line, new_line,
                    target="app.py", environment="local-staging"):
    """Models cannot approve actions; only this narrowly defined fixture change is allowed."""
    if environment != "local-staging":
        return RepairDecision(False, "This worker cannot deploy outside local staging", environment=environment)
    if target != "app.py":
        return RepairDecision(False, "Only the demo application file may change")
    if hashlib.sha256(candidate.encode()).hexdigest() != expected_digest:
        return RepairDecision(False, "Candidate changed after its digest was recorded")
    if original.count(old_line) != 1 or candidate != original.replace(old_line, new_line):
        return RepairDecision(False, "Change is outside the approved one-line repair")
    return RepairDecision(True, "Exact approved fixture repair; local staging only")


def recovery_gate(tests, measurements, minimum_requests=30, baseline=None,
                  minimum_seconds=1.0, latency_limit_ms=200.0, latency_ratio=3.0):
    """A trusted three-way gate. Missing data can never become a pass."""
    def number(value):
        return type(value) in (int, float) and math.isfinite(value) and value >= 0

    count = measurements.get("requests")
    correct = measurements.get("correct_responses")
    errors = measurements.get("server_errors")
    seconds = measurements.get("observation_seconds")
    p95 = measurements.get("p95_latency_ms")
    samples = measurements.get("latency_samples")
    counts_valid = (type(count) is int and count >= 0 and type(correct) is int
                    and type(errors) is int and 0 <= correct <= count and 0 <= errors <= count
                    and correct + errors <= count)
    latency_valid = number(p95) and type(samples) is int and samples == count and count > 0
    baseline_p95 = (baseline or {}).get("p95_latency_ms")
    limit = max(latency_limit_ms, baseline_p95 * latency_ratio) if number(baseline_p95) else latency_limit_ms
    gates = [
        {"name": "Protected tests", "state": "PASS" if tests.get("passed") is True else "FAIL", "observed": tests.get("passed"), "required": True},
        {"name": "Request sample", "state": "PASS" if counts_valid and count >= minimum_requests else "INSUFFICIENT", "observed": count, "required": minimum_requests},
        {"name": "Observation window", "state": "PASS" if number(seconds) and seconds >= minimum_seconds else "INSUFFICIENT", "observed": seconds, "required": f">= {minimum_seconds}s"},
        {"name": "Correct results", "state": ("PASS" if correct == count else "FAIL") if counts_valid and count > 0 else "INSUFFICIENT", "observed": correct, "required": count},
        {"name": "Server errors", "state": ("PASS" if errors == 0 else "FAIL") if counts_valid and count > 0 else "INSUFFICIENT", "observed": errors, "required": 0},
        {"name": "p95 latency", "state": ("PASS" if p95 <= limit else "FAIL") if latency_valid else "INSUFFICIENT", "observed": p95, "required": f"<= {round(limit, 2)}ms"},
    ]
    if any(g["state"] == "FAIL" for g in gates):
        decision = "FAIL"
    elif any(g["state"] == "INSUFFICIENT" for g in gates):
        decision = "INCONCLUSIVE"
    else:
        decision = "PASS"
    return {"decision": decision, "passed": decision == "PASS", "gates": gates,
            "checks": {g["name"]: g["state"] == "PASS" for g in gates},
            "action": {"PASS": "Declare verified in local staging", "FAIL": "Abort and roll back", "INCONCLUSIVE": "Do not promote; escalate for a longer observation"}[decision],
            "scope": "Local synthetic canary; thresholds are demo policy, not a production SLO or statistical guarantee"}
