"""Bounded, read-only evidence import. Imported files are never executed."""
import hashlib
import re
from pathlib import Path

EXTENSIONS = {".log", ".txt", ".json", ".jsonl", ".ndjson", ".csv", ".yaml", ".yml",
              ".toml", ".ini", ".conf", ".xml", ".py", ".js", ".ts", ".tsx",
              ".jsx", ".java", ".go", ".rs", ".cs", ".cpp", ".c", ".h",
              ".sql", ".sh", ".ps1", ".md", ".properties"}
MAX_FILE = 256 * 1024
MAX_TOTAL = 1024 * 1024


def redact(text):
    text = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+", r"\1[REDACTED]", text)
    text = re.sub(r'''(?ix)(["']?(?:api[_-]?key|password|secret|access[_-]?token|token)["']?\s*[:=]\s*)("[^"\r\n]*"|'[^'\r\n]*'|[^\s,;}]+)''',
                  r'\1"[REDACTED]"', text)
    return text


def collect(root, paths):
    root = Path(root).resolve(strict=True)
    records, skipped = [], []
    total = 0
    for name in paths:
        if len(records) >= 30:
            skipped.append({"path": str(name), "reason": "30-file limit"})
            continue
        relative = Path(name)
        path = (root / relative).resolve()
        if relative.is_absolute() or not path.is_relative_to(root):
            raise ValueError("Evidence paths must remain inside the selected root")
        if (path.name.startswith(".env") or path.name.lower() in {"credentials", "id_rsa", "id_ed25519"}
                or path.suffix.lower() not in EXTENSIONS):
            skipped.append({"path": str(name), "reason": "unsupported or sensitive filename"})
            continue
        if not path.is_file():
            skipped.append({"path": str(name), "reason": "not a regular file"})
            continue
        size = path.stat().st_size
        if size > MAX_FILE or total + size > MAX_TOTAL:
            skipped.append({"path": str(name), "reason": "size limit; export a smaller incident window"})
            continue
        with path.open("rb") as stream:
            raw = stream.read(MAX_FILE + 1)
        if len(raw) > MAX_FILE or total + len(raw) > MAX_TOTAL:
            skipped.append({"path": str(name), "reason": "size limit"})
            continue
        total += len(raw)
        try:
            if b"\x00" in raw:
                raise UnicodeError()
            text = raw.decode("utf-8")
        except UnicodeError:
            skipped.append({"path": str(name), "reason": "binary or non-UTF-8 file"})
            continue
        clean = redact(text)
        records.append({"id": f"E{len(records)+1}", "path": str(relative),
                        "sha256": hashlib.sha256(raw).hexdigest(),
                        "text": "\n".join(f"{i}: {line}" for i, line in enumerate(clean.splitlines(), 1))})
    return {"records": records, "skipped": skipped,
            "notice": "Read-only import. Redaction is best-effort; review before external transmission."}
