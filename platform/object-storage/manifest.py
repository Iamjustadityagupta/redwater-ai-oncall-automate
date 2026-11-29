import hashlib

def object_key(data: bytes):
    return "sha256/"+hashlib.sha256(data).hexdigest()
