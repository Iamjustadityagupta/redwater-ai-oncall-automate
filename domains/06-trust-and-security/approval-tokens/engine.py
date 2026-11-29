import secrets,time,re
from threading import Lock
class ApprovalTokens:
    """Process-local single-use approvals; not a distributed identity service."""
    def __init__(self,clock=time.monotonic): self.clock=clock; self.items={}; self.lock=Lock()
    def issue(self,tenant,digest,environment,ttl=60):
        if not tenant or not re.fullmatch(r"[a-f0-9]{64}",digest) or environment!="local-staging" or not 0<ttl<=300: raise ValueError("invalid approval")
        with self.lock:
            now=self.clock(); self.items={k:v for k,v in self.items.items() if v[3]>now}
            if len(self.items)>=10000: raise RuntimeError("approval capacity exceeded")
            token=secrets.token_urlsafe(32); self.items[token]=(tenant,digest,environment,now+ttl)
        return token
    def consume(self,token,tenant,digest,environment):
        with self.lock: item=self.items.pop(token,None)
        return bool(item and item[:3]==(tenant,digest,environment) and item[3]>self.clock())
