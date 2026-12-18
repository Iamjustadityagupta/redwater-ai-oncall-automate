"""HMAC-SHA256 key rotation and detached, domain-separated JSON authentication."""
import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = b"AEGIS/evidence/v2\0"


def canonical(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _home():
    return Path(os.getenv("AEGIS_KEY_DIR") or ROOT / ".aegis-private").resolve()


def _store(key):
    home = _home()
    kid = hashlib.sha256(key).hexdigest()[:24]
    home.mkdir(parents=True, mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=home, delete=False) as f:
        f.write(key)
    os.replace(f.name, home / (kid + ".key"))
    return kid


def rotate():
    """Keep prior keys for verification. Replace the active pointer atomically."""
    kid = _store(secrets.token_bytes(32))
    with tempfile.NamedTemporaryFile(dir=_home(), delete=False) as f:
        f.write(kid.encode("ascii"))
    os.replace(f.name, _home() / "active")
    return kid


def _get(kid=None):
    home = _home()
    if kid is None:
        if not (home / "active").exists():
            kid = rotate()
        else:
            kid = (home / "active").read_text("ascii")
    if not isinstance(kid, str) or not re.fullmatch("[a-f0-9]{24}", kid):
        raise ValueError("Invalid key ID")
    path = home / (kid + ".key")
    if path.is_symlink() or not path.is_file():
        raise ValueError("Untrusted or retired signing key")
    key = path.read_bytes()
    if len(key) != 32 or hashlib.sha256(key).hexdigest()[:24] != kid:
        raise ValueError("Invalid signing key")
    return kid, key


def sign(record, purpose="manifest"):
    kid, key = _get()
    data = DOMAIN + canonical([purpose, kid, record])
    return {"algorithm": "HMAC-SHA256", "key_id": kid, "tag": hmac.digest(key, data, "sha256").hex()}


def authenticate(record, signature, purpose="manifest"):
    if (not isinstance(signature, dict) or set(signature) != {"algorithm", "key_id", "tag"}
            or signature.get("algorithm") != "HMAC-SHA256" or not isinstance(signature["key_id"], str)
            or not isinstance(signature["tag"], str) or not re.fullmatch("[a-f0-9]{64}", signature["tag"])):
        raise ValueError("Missing or malformed evidence authentication")
    kid, key = _get(signature["key_id"])
    expected = hmac.digest(key, DOMAIN + canonical([purpose, kid, record]), "sha256").hex()
    if not hmac.compare_digest(expected, signature["tag"]):
        raise ValueError("Evidence authentication failed")
    return kid


def main():
    from oncall.proof import verify_proof
    parser = argparse.ArgumentParser(description=__doc__)
    ops = parser.add_subparsers(dest="op", required=True)
    ops.add_parser("rotate")
    ops.add_parser("verify").add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.op == "rotate":
        print(json.dumps({"active_key_id": rotate()}))
    else:
        result = verify_proof(args.folder, require_signed=True)
        print(json.dumps(result, indent=2))
        return int(not result["valid"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
