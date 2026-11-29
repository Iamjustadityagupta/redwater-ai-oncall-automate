from threading import Lock
class Quotas:
    def __init__(self,limit=1): self.limit=limit; self.active={}; self.lock=Lock()
    def acquire(self,tenant):
        with self.lock:
            if self.active.get(tenant,0)>=self.limit: raise RuntimeError("quota exceeded")
            self.active[tenant]=self.active.get(tenant,0)+1
    def release(self,tenant):
        with self.lock:
            if self.active.get(tenant,0): self.active[tenant]-=1
