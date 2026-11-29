def severity(error_rate, affected_services):
    if error_rate is None: return "UNKNOWN"
    if not 0<=error_rate<=1 or affected_services<0: raise ValueError("invalid impact")
    return "SEV1" if error_rate>=.5 and affected_services>=2 else "SEV2" if error_rate>=.2 else "SEV3" if error_rate>0 else "NONE"
