import hashlib,hmac

def sha256(data:bytes): return hashlib.sha256(data).hexdigest()
def matches(data:bytes,digest:str): return hmac.compare_digest(sha256(data),digest)
