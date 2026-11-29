from collections import deque
from threading import Lock
from packages.domain_loader import domain
normalize = domain("domains.01-observability.signal-normalizer.engine").normalize
class Collector:
    def __init__(self, capacity=10000):
        self.events=deque(maxlen=capacity); self.lock=Lock()
    def ingest(self, raw):
        event=normalize(raw)
        with self.lock: self.events.append(event)
        return event
    def snapshot(self):
        with self.lock: return [dict(x) for x in self.events]
