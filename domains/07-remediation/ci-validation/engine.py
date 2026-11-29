def gate(checks,required):
    return bool(required) and all(checks.get(name)=="success" for name in required)
