"""Hash-linked audit trail, authenticated manifests and pinned legacy recordings."""
from oncall import signing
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


# These exact read-only historical manifests predate signing.
LEGACY = {
    "8a2174ae3727f6329bd2c89af49e3511c4935761398ac048073093cb7a335816",
    "8dac05c8a3fc003f339ae805982b0ec80d7120e123341da60e1ac9cc7cd336a2",
    "98e7fec01e8333da4915590bfa463fa50054404b0098c1cb119ebbd3c9bcba37",
    "9ab10c078c5c392d7875b714d3103ca067542ab237180137aef08ec6fe222bc3",
    "ac504bf8cd6138cd7cb8b9565973e07819e6555137c21245354710eacc6df221",
    "bd49075a74602ae7a34fa4eefe0eb4dc9cb246bc4406a9e848e140248592ba13",
    "ea74da02b1e452b57c7c02c4d79b436676d80df3a1951e2f1ce74add533f930a",
    "ea95eba39752ed18236fe987b97aeab37fa7458acf8b3435e01a1670f620cc14",
}


def _files(folder):
    files = {}
    for entry in folder.rglob("*"):
        if entry.is_symlink() or not entry.resolve().is_relative_to(folder):
            raise ValueError("Unsafe evidence path")
        if entry.is_file() and entry != folder / "proof-manifest.json":
            files[entry.relative_to(folder).as_posix()] = digest(entry.read_bytes())
    return dict(sorted(files.items()))


def seal(folder):
    folder = Path(folder).resolve()
    data = {"version": 2, "algorithm": "sha256", "files": _files(folder)}
    manifest = {**data, "signature": signing.sign(data)}
    (folder / "proof-manifest.json").write_bytes(signing.canonical(manifest))
    return manifest


def verify_proof(folder, *, require_signed=False):
    folder = Path(folder).resolve()
    errors, kid = [], None
    try:
        path = folder / "proof-manifest.json"
        if path.is_symlink():
            raise ValueError("Unsafe manifest")
        raw = path.read_bytes()
        manifest = json.loads(raw)
        files = manifest["files"]
        if manifest.get("algorithm") != "sha256" or not isinstance(files, dict):
            raise ValueError("Unsupported manifest")
        if manifest.get("version") == 2:
            if raw != signing.canonical(manifest):
                raise ValueError("Noncanonical manifest")
            signature = manifest.pop("signature")
            kid = signing.authenticate(manifest, signature)
            if files != _files(folder):
                errors.append("Evidence file set or digest changed")
        elif require_signed or digest(raw) not in LEGACY:
            raise ValueError("An authenticated manifest is required")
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
    return {"valid": not errors, "errors": errors, "authenticated": bool(kid and not errors),
            "key_id": kid, "meaning": "HMAC and inventory checked" if kid and not errors else
            ("Pinned historical recording, unsigned" if not errors else "Evidence verification failed")}
