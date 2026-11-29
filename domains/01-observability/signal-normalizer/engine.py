import math
from datetime import datetime, timezone

def normalize(raw):
    service = raw.get("service")
    if not isinstance(service, str) or not service.strip() or len(service)>128:
        raise ValueError("service required")
    stamp = datetime.fromisoformat(raw["timestamp"].replace("Z", "+00:00"))
    if stamp.tzinfo is None: raise ValueError("timezone required")
    latency = raw.get("latency_ms", 0)
    if type(latency) not in (int,float) or not math.isfinite(latency) or latency<0: raise ValueError("invalid latency")
    status = raw.get("status", 200)
    if type(status) is not int or not 100<=status<=599: raise ValueError("invalid status")
    return {"service":service.strip(),"timestamp":stamp.astimezone(timezone.utc).isoformat(),"status":status,"latency_ms":latency,"trace_id":str(raw.get("trace_id", ""))[:128]}
