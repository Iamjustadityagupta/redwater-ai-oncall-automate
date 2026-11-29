def propose_change(config,key,expected,replacement,allowlist):
    if key not in allowlist or key not in config or config[key]!=expected: raise PermissionError("configuration precondition failed")
    return {**config,key:replacement}
