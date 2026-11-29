from threading import Lock
import time
class Deduplicator:
    def __init__(self, ttl=300, capacity=10000, clock=time.monotonic):
        self.ttl=ttl; self.capacity=capacity; self.clock=clock; self.seen={}; self.lock=Lock()
    def accept(self, key):
        with self.lock:
            now=self.clock(); self.seen={k:v for k,v in self.seen.items() if now-v<self.ttl}
            if key in self.seen: return False
            if len(self.seen)>=self.capacity: raise RuntimeError("deduplication capacity exceeded")
            self.seen[key]=now; return True
