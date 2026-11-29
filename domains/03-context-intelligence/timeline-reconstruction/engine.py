from datetime import datetime

def timeline(events):
    def key(e):
        t=datetime.fromisoformat(e["timestamp"].replace("Z","+00:00"))
        if t.tzinfo is None: raise ValueError("timezone required")
        return t
    return sorted(events,key=key)
