import hashlib,hmac,json

def decode(raw,signature,secret):
    if len(raw)>1024*1024: raise ValueError("body too large")
    if not secret: raise ValueError("missing secret")
    expected="sha256="+hmac.new(secret,raw,hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected,signature): raise PermissionError("invalid signature")
    value=json.loads(raw)
    if not isinstance(value,dict): raise ValueError("object required")
    return value
