def latency_ratio(candidate,reference):
    if reference is None or candidate is None or reference<=0: return None
    return candidate/reference
