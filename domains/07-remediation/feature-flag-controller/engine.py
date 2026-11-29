def propose(flags,key,value,allowlist):
    if key not in allowlist or key not in flags or type(value) is not bool: raise PermissionError("flag change denied")
    return {**flags,key:value}
