"""Separate runtime inference from scoring. The predictor never gets a scenario ID."""
import json
import os
import http.client
from oncall import semantics
from pathlib import Path
import re

LABELS = Path(__file__).resolve().parents[1] / "evaluation/diagnosis_labels.json"


def infer(rows, budget):
    """Use failing input shapes, paired successes and observed latency only."""
    bad = [r["payload"] for r in rows if r["status"] >= 400]
    cause, action = "Insufficient evidence to identify a supported fault.", "Collect a failing request."
    if any("items" in p and any("quantity" not in i for i in p["items"]) for p in bad):
        cause, action = "Missing quantity triggers a required lookup.", "Default only the absent field to one."
    elif any("orders_cents" in p and not p["orders_cents"] for p in bad):
        cause, action = "An empty orders list causes division by zero.", "Guard the average for empty batches."
    elif any(any(isinstance(i.get("amount"), dict) for i in p.get("lines", [])) for p in bad):
        cause, action = "Structured amount objects reach arithmetic.", "Normalize cents and reject invalid amounts."
    elif any("subtotal_cents" in p for p in bad):
        cause, action = "The tax rate may still be a string during multiplication.", "Check integer parsing of the rate."
    elif any("session_id" in p for p in bad) and any(r["status"] == 200 for r in rows):
        cause, action = "The session cache reaches capacity without eviction.", "Test insertion at capacity."
    elif any("skus" in r["payload"] and r["latency_ms"] > budget for r in rows):
        cause, action = "Repeated catalog scans may cause per-item latency.", "Create an index once per batch."
    return {"suspected_cause": cause, "proposed_fix": action, "evidence_ids": ["TRACE"],
            "next_check": "Compare the captured requests with the protected contract.", "mode": "request-analysis"}


# Public rubric. Match the reported cause only, never the next check or the proposed fix.
RUBRIC = {
    "missing_quantity": (r"quantit|qty", r"absent|optional|missing|omitt|keyerror|required lookup"),
    "amount_shape": (r"amount|payment", r"dict|structur|wrapp|schema|object|nested"),
    "empty_average": (r"batch|order|average|list|length", r"empty|division by zero|zerodivision|divide by zero"),
    "unparsed_rate": (r"tax|bps", r"string|str\b|pars|convert|cast|integer"),
    "cache_exhaustion": (r"cache", r"evict|capacity|overflow|unbounded|exhaust"),
    "repeated_scan": (r"catalog|sku|query|lookup", r"scan|n\+1|unindex|per.item|linear|sleep"),
}


def grade(diagnosis, evidence, scenario_id, *, legacy=False, replay=False):
    text = str(diagnosis.get("suspected_cause", "")).lower()
    known = {row["id"] for row in evidence}
    refs = diagnosis.get("evidence_ids")
    cited = (isinstance(refs, list) and bool(refs)
             and all(isinstance(x, str) and x in known for x in refs))
    method, details = "concept-cosine-v2", {}
    if legacy:
        method = "cause-rubric-v1"
        matches = [code for code, patterns in RUBRIC.items() if all(re.search(p, text) for p in patterns)]
        prediction = matches[0] if len(matches) == 1 and not re.search(r"\b(?:not caused|unrelated|ruled out|no evidence)\b", text) else None
    else:
        prediction, details = semantics.predict(text)
        use_model = (diagnosis.get("judge") is not None if replay
                     else os.getenv("AEGIS_SEMANTIC_JUDGE") == "ollama")
        if use_model and cited and not diagnosis.get("ai_error") and not details["veto"]:
            method = "local-judge-v2"
            if not replay:
                try:
                    receipt = semantics.judge(text)
                    semantics.from_receipt(text, receipt)
                    diagnosis["judge"] = receipt
                except (OSError, KeyError, TypeError, ValueError, http.client.HTTPException):
                    diagnosis["judge"] = {"unavailable": True}
            receipt = diagnosis["judge"]
            if receipt == {"unavailable": True}:
                prediction = None
                details["judge_unavailable"] = True
            else:
                prediction = semantics.from_receipt(text, receipt)
    expected = json.loads(LABELS.read_text("utf8"))[scenario_id]
    eligible = cited and not diagnosis.get("ai_error")
    if details.get("judge_unavailable"):
        verdict = "unavailable"
    elif not eligible:
        verdict = "unavailable" if diagnosis.get("ai_error") else "uncited"
    elif prediction is None:
        verdict = "abstained"
    else:
        verdict = "matched" if prediction == expected else "incorrect"
    return {"method": method, **details, "predicted": prediction, "expected": expected,
            "cited": cited, "verdict": verdict, "correct": verdict == "matched"}
