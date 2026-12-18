"""One-use browser approvals, tied to the latest plan for an incident."""
import secrets
import threading
import time


class ReviewSessions:
    def __init__(self, *, clock=time.monotonic, lifetime=600):
        self.clock = clock
        self.lifetime = lifetime
        self.pending = {}
        self.lock = threading.Lock()

    def issue(self, incident_id, plan):
        token = secrets.token_urlsafe(32)
        with self.lock:
            now = self.clock()
            self.pending = {k:v for k,v in self.pending.items() if v[0] > now}
            self.pending[incident_id] = (now + self.lifetime, token, plan["repo"], plan["approval_sha256"])
        return token

    def consume(self, incident_id, repo, digest, token, confirmation):
        with self.lock:
            record = self.pending.get(incident_id)
            if (not record or self.clock() >= record[0] or not isinstance(token, str)
                    or not secrets.compare_digest(record[1].encode(), token.encode())
                    or record[2:] != (repo, digest) or confirmation != digest[-8:]):
                raise ValueError("Review expired or mismatched. Generate a fresh plan and confirm the digest.")
            del self.pending[incident_id]
