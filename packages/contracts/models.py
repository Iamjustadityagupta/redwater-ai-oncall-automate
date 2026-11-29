from dataclasses import dataclass, field
from typing import Literal

@dataclass(frozen=True)
class Evidence:
    id: str
    path: str
    sha256: str
    text: str

@dataclass(frozen=True)
class Hypothesis:
    cause: str
    evidence_ids: tuple[str, ...]
    next_check: str
    confidence: float
    def __post_init__(self):
        if not self.evidence_ids or not 0 <= self.confidence <= 1:
            raise ValueError("Hypothesis requires citations and bounded confidence")

@dataclass(frozen=True)
class Remediation:
    target: str
    candidate_sha256: str
    environment: str = "local-staging"

@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    reason: str

@dataclass(frozen=True)
class RecoveryProof:
    decision: Literal["PASS", "FAIL", "INCONCLUSIVE"]
    gates: tuple[dict, ...]
    @property
    def passed(self):
        return self.decision == "PASS"

@dataclass
class Incident:
    id: str
    status: str = "RUNNING"
    timeline: list[dict] = field(default_factory=list)
