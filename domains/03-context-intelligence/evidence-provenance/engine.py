import hashlib

def verify_raw(record, raw):
    return hashlib.sha256(raw).hexdigest()==record.get("sha256")
