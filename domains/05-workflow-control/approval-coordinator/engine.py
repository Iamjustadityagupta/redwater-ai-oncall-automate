from packages.domain_loader import domain
Tokens=domain("domains.06-trust-and-security.approval-tokens.engine").ApprovalTokens
class ApprovalCoordinator:
    def __init__(self): self.tokens=Tokens()
    def approve(self,actor,digest,environment):
        if actor.role!="approver" or environment!="local-staging": raise PermissionError("Approval refused")
        return self.tokens.issue(actor.tenant,digest,environment)
