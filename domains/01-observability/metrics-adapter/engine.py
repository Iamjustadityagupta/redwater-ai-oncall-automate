import math

def summarize(events):
    samples=list(events); n=len(samples)
    latency=sorted(x["latency_ms"] for x in samples)
    return {"requests":n,"errors":sum(x["status"]>=500 for x in samples),"p95_ms":latency[math.ceil(.95*n)-1] if n else None}
