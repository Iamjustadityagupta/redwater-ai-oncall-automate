import re
from pathlib import Path

def tenant_root(root,tenant):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",tenant): raise ValueError("invalid tenant")
    root=Path(root).resolve(); path=(root/tenant).resolve()
    if not path.is_relative_to(root) or path==root: raise PermissionError("tenant escape")
    return path
