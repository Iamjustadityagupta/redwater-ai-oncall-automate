from contextlib import contextmanager
from threading import Lock
class IncidentLocks:
    def __init__(self): self.guard=Lock(); self.active=set()
    @contextmanager
    def claim(self,key):
        with self.guard:
            if key in self.active: raise RuntimeError("Incident already running")
            self.active.add(key)
        try: yield
        finally:
            with self.guard: self.active.remove(key)
