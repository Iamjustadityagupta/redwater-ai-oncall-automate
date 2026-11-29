import os

def assert_enabled():
    if os.getenv("AEGIS_DISABLE_REMEDIATION", "0")!="0": raise PermissionError("Remediation disabled by operator")
