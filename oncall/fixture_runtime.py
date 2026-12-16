"""Small local incident classifier and exact-input CI evidence for the seeded services."""
from collections import Counter
from functools import lru_cache
import json
import math
from pathlib import Path
import re

from . import hackdays

DEMO = Path(__file__).resolve().parents[1] / "demo"
CATALOG = DEMO / "fault-injection" / "catalog"
ENGINES = ("ollama", "docker-model")
ADVICE = {
    "null-pointer-deploy": "Check missing quantities separately from invalid quantities. Default only an absent key.",
    "wrong-env-config": "Parse the tax configuration as an integer and verify the computed tax on a small input.",
    "division-zero-crash": "Guard the empty batch before division and test both empty and nonempty batches.",
    "bad-dependency-schema": "Validate and normalize both the integer and the structured payment amount.",
    "memory-cache-leak": "Enforce bounded eviction before insertion and exercise the capacity boundary.",
    "slow-query-regression": "Check indexed lookup and measure p95 for both hits and misses.",
}


def terms(text):
    return Counter(re.findall(r"[a-z][a-z0-9]{2,}", text.lower()))


@lru_cache(maxsize=1)
def index():
    docs, freq = {}, Counter()
    for name, advice in ADVICE.items():
        row = json.loads((CATALOG / name / "scenario.json").read_text("utf8"))
        features = terms(" ".join([row["service"], row["title"], row["issue"], advice]))
        docs[name] = (row, features)
        freq.update(features.keys())
    idf = {key: math.log((len(docs) + 1) / n) for key, n in freq.items() if n < len(docs)}
    return docs, idf


def diagnose(evidence):
    """TF-IDF nearest-neighbour retrieval. Unknown inputs must not receive a fabricated fix."""
    docs, idf = index()
    def vector(words):
        values = {k: (1 + math.log(v)) * idf[k] for k, v in words.items() if k in idf}
        scale = math.sqrt(sum(v*v for v in values.values())) or 1
        return {k: v / scale for k, v in values.items()}

    vectors = [(s["id"], vector(terms(s["text"]))) for s in evidence["records"]]
    hits = []
    for name, (meta, words) in docs.items():
        target = vector(words)
        for ident, sample in vectors:
            score = sum(target.get(k, 0) * v for k, v in sample.items())
            if len(target.keys() & sample.keys()) >= 2:
                hits.append((score, name, ident))
    score, name, ident = max(hits, default=(0, "", ""))
    matched = score >= .18
    return {
        "mode": "local-retrieval",
        "suspected_cause": docs[name][0]["issue"] if matched else "No close match among the six seeded failure patterns.",
        "proposed_fix": ADVICE[name] if matched else "Inspect the first failing request before making changes.",
        "next_check": "Compare the hypothesis with the failing input and run the protected contract.",
        "evidence_ids": [ident] if matched else [],
        "diagnosed_correctly": None,
        "ai_review": {"selected_provider": "Local TF-IDF", "automatic_authority": False,
                      "matched_scenario": name if matched else None, "cosine_similarity": round(score, 4)},
    }


@lru_cache(maxsize=1)
def archive():
    try:
        return json.loads((DEMO / "fixture-checks.json").read_text("utf8"))
    except (OSError, ValueError):
        return {}


def receipt(engine, name, digest):
    pack = archive().get(engine, {})
    item = pack.get("results", {}).get(name, {})
    if not digest or item.get("approval_sha256") != digest:
        return None
    if engine == "docker":
        if (item.get("baseline") != {"contract_marker": True, "exit_code": 1}
                or item.get("candidate") != {"contract_marker": True, "exit_code": 0}
                or not re.fullmatch(r"sha256:[a-f0-9]{64}", item.get("image", ""))):
            return None
    elif engine not in ENGINES or not item.get("review") or not item.get("model"):
        return None
    return {**item, "engine": engine, "run": pack["run"], "commit": pack["commit"]}


@lru_cache(maxsize=1)
def coverage():
    summary = {}
    for name in ADVICE:
        folder = CATALOG / name
        digest = hackdays.semantic(folder / "broken", folder / "healthy", folder / "contract.py")["approval_sha256"]
        for engine in (*ENGINES, "docker"):
            item = receipt(engine, name, digest)
            if item:
                entry = summary.setdefault(engine, {"scenarios": [], "model": item.get("model"), "run": item["run"]})
                entry["scenarios"].append(name)
    return summary
