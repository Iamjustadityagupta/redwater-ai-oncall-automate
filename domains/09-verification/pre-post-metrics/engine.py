def compare(before,after):
    return {key:after[key]-before[key] if isinstance(before.get(key),(int,float)) and isinstance(after.get(key),(int,float)) else None for key in ("error_rate","p95_latency_ms","throughput_rps")}
