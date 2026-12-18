"""Verify the package inventory and optionally pin its signing-key fingerprint."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def verify(root, *, key_id=None, hashes_only=False):
    inventory = (root / "SHA256SUMS").read_bytes()
    signed = False
    if hashes_only and key_id:
        raise ValueError("A pinned key requires signature verification")
    fingerprint = None
    if not hashes_only:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        envelope = json.loads((root / "release-signature.json").read_bytes())
        if envelope["algorithm"] != "Ed25519":
            raise ValueError("Unexpected signing method")
        public = bytes.fromhex(envelope["public_key"])
        fingerprint = sha256(public).hexdigest()
        if key_id and key_id.lower() != fingerprint:
            raise ValueError("Unexpected signing key")
        Ed25519PublicKey.from_public_bytes(public).verify(
            bytes.fromhex(envelope["signature"]), b"AEGIS/release/v1\0" + inventory)
        signed = True
    seen = set()
    for line in inventory.decode("utf8").splitlines():
        digest, name = line.split("  ", 1)
        path = root / name
        if (not re.fullmatch("[a-f0-9]{64}",digest) or name in seen or path.is_symlink()
                or not path.resolve().is_relative_to(root.resolve()) or not path.is_file()):
            raise ValueError(f"Missing or unsafe inventory path: {name}")
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Changed file: {name}")
        seen.add(name)
    if not seen:
        raise ValueError("Empty inventory")
    return {"listed_files_verified":len(seen), "signature_verified": signed,
            "key_sha256":fingerprint, "key_pinned": bool(key_id)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key-id")
    parser.add_argument("--hashes-only",action="store_true")
    args = parser.parse_args()
    print(json.dumps(verify(ROOT,key_id=args.key_id,hashes_only=args.hashes_only),indent=2))
