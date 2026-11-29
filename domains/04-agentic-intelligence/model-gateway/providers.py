"""Optional live Gemini diagnosis; no generated code is executed."""
import json
import os

SCHEMA = {"type": "object", "properties": {
    "suspected_cause": {"type": "string"},
    "evidence_ids": {"type": "array", "items": {"type": "string"}},
    "next_check": {"type": "string"},
    "proposed_fix": {"type": "string"},
}, "required": ["suspected_cause", "evidence_ids", "next_check", "proposed_fix"]}


def validate_diagnosis(value, evidence):
    if not isinstance(value, dict):
        raise ValueError("Diagnosis must be an object")
    for field in ("suspected_cause", "next_check", "proposed_fix"):
        if not isinstance(value.get(field), str) or not 0 < len(value[field]) <= 12000:
            raise ValueError(f"Invalid diagnosis field: {field}")
    citations = value.get("evidence_ids")
    valid_ids = {item["id"] for item in evidence["records"]}
    if not isinstance(citations, list) or not citations or not all(isinstance(x, str) and x in valid_ids for x in citations):
        raise ValueError("Diagnosis must cite supplied evidence IDs")
    return {key: value[key] for key in SCHEMA["required"]}


def gemini_diagnose(evidence):
    from packages.domain_loader import domain
    return domain('domains.04-agentic-intelligence.model-gateway.omega_ai').analyze(evidence,'gemini',consent=True)


def gemini_propose(evidence):
    from packages.domain_loader import domain
    return domain('domains.04-agentic-intelligence.model-gateway.omega_ai').propose(evidence,'gemini',consent=True)
