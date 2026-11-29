import hashlib

def plan(known_good,expected_sha256):
    if hashlib.sha256(known_good).hexdigest()!=expected_sha256: raise ValueError("rollback artifact mismatch")
    return {"strategy":"restore-known-good","sha256":expected_sha256}
