from dataclasses import dataclass
@dataclass(frozen=True)
class Actor:
    tenant: str
    role: str

def require(actor, action):
    allowed={"viewer":{"read"},"operator":{"read","demo"},"approver":{"read","approve"}}
    if action not in allowed.get(actor.role,set()): raise PermissionError("Role does not permit action")
