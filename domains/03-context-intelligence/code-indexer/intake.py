"""Turn user-provided context and files into a reviewable incident bundle."""
import hashlib
import json
import re
from oncall.evidence import redact


def prepare_intake(bundle, context=None, pasted_logs=""):
    context = context or {}
    if not isinstance(context, dict):
        raise ValueError("Incident context must be an object")
    cleaned = {}
    for field, limit in {"service": 150, "symptoms": 4000, "started_at": 150, "recent_changes": 4000}.items():
        value = context.get(field, "")
        if not isinstance(value, str) or len(value) > limit:
            raise ValueError(f"Invalid or oversized {field}")
        if value.strip():
            cleaned[field] = redact(value.strip())
    if not isinstance(pasted_logs, str) or len(pasted_logs.encode()) > 256 * 1024:
        raise ValueError("Pasted logs must be at most 256 KiB")
    records = list(bundle["records"])

    def append(path, value):
        records.append({"id": f"E{len(records)+1}", "path": path,
                        "sha256": hashlib.sha256(value.encode()).hexdigest(),
                        "text": "\n".join(f"{i}: {line}" for i, line in enumerate(value.splitlines(), 1))})

    if pasted_logs.strip():
        append("pasted-logs.log", redact(pasted_logs))
    if cleaned:
        append("incident-context.json", json.dumps(cleaned, indent=2))
    if not records:
        raise ValueError("Provide logs, a supported file, or incident context")
    log_records = [r for r in records if r["path"].lower().endswith((".log", ".jsonl", ".ndjson", ".txt"))]
    matches = []
    for record in log_records:
        for line in record["text"].splitlines():
            if re.search(r"\b(error|fatal|exception|traceback|timeout|timed out|refused|5\d\d)\b", line, re.I):
                matches.append({"evidence_id": record["id"], "excerpt": line[:600]})
    missing = []
    if not log_records:
        missing.append("Add logs from the failure window.")
    if not cleaned.get("symptoms"):
        missing.append("Describe what failed and what you expected.")
    if not cleaned.get("started_at"):
        missing.append("Add the approximate failure time and timezone.")
    if not cleaned.get("recent_changes"):
        missing.append("Describe a recent deployment/config change, or state that none is known.")
    return {**bundle, "records": records, "context": cleaned, "summary": {
        "method": "Local text checks, not an AI diagnosis",
        "evidence_count": len(records), "log_file_count": len(log_records),
        "error_line_count": len(matches), "error_excerpts": matches[:12],
        "missing_context": missing,
    }}
