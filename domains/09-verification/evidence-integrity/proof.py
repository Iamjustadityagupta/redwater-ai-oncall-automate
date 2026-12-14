"""Hash-linked audit events and portable, independently checkable file manifests.

Checks detect changes relative to the supplied manifest, not malicious replacement
of both evidence and manifest. No signatures or external trust anchor are claimed.
"""
import hashlib
import json
from pathlib import Path


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


class AuditTrail:
    def __init__(self, path):
        self.path = Path(path)
        self.previous = "0" * 64
        self.sequence = 0

    def append(self, event):
        self.sequence += 1
        item = {"sequence": self.sequence, "previous": self.previous, "event": event}
        item["hash"] = digest(canonical(item))
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(item) + "\n")
        self.previous = item["hash"]


def seal(folder):
    folder = Path(folder)
    selected = ["incident.json", "audit.jsonl", "observations.txt", "evidence.json", "repair.diff",
                "baseline.jsonl", "failure.jsonl", "recovery.jsonl", "rollback.jsonl",
                "reference.jsonl", "canary-samples.json",
                "verification-contract.py", "rollback-samples.json",
                "proposal/proposal.json", "proposal/patch.diff", "proposal/verification.json",
                "proposal/baseline/app.py", "proposal/candidate/app.py",
                "candidate/app.py", "broken/app.py", "healthy/app.py"]
    manifest = {"version": 1, "algorithm": "sha256", "files": {
        name: digest((folder/name).read_bytes()) for name in selected if (folder/name).is_file()},
        "notice": "Integrity relative to this manifest; unsigned, not a tamper-proof or authenticity guarantee."}
    (folder/"proof-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def verify_proof(folder):
    folder = Path(folder).resolve()
    errors = []
    try:
        manifest = json.loads((folder/"proof-manifest.json").read_text(encoding="utf-8"))
        files = manifest["files"]
        if manifest.get("version") != 1 or manifest.get("algorithm") != "sha256" or not isinstance(files, dict):
            raise ValueError("Unsupported manifest")
        if not {"incident.json", "audit.jsonl"}.issubset(files):
            raise ValueError("Manifest lacks required incident and audit files")
        for name, expected in files.items():
            path = (folder/name).resolve()
            if Path(name).is_absolute() or not path.is_relative_to(folder):
                raise ValueError("Manifest path escapes incident directory")
            if not path.is_file() or digest(path.read_bytes()) != expected:
                errors.append(f"Missing or changed: {name}")
        previous = "0" * 64
        observed = []
        for sequence, line in enumerate((folder/"audit.jsonl").read_text(encoding="utf-8").splitlines(), 1):
            item = json.loads(line)
            checksum = item.pop("hash")
            if item.get("sequence") != sequence or item.get("previous") != previous or digest(canonical(item)) != checksum:
                errors.append(f"Invalid audit chain at event {sequence}")
            previous = checksum
            observed.append(item["event"])
        incident = json.loads((folder/"incident.json").read_text(encoding="utf-8"))
        if not observed or incident.get("timeline", []) != observed:
            errors.append("Audit events differ from incident timeline")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        errors.append(f"Invalid proof bundle: {type(exc).__name__}")
    return {"valid": not errors, "errors": errors,
            "meaning": "File integrity only. Review recovery gates separately; this is not a digital signature."}
