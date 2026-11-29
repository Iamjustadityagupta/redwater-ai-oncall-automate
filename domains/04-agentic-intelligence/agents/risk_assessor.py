def run(plan):
    allowed=plan.get("scope")=="local-staging" and plan.get("target")=="app.py" and plan.get("strategy")=="known-fixture-patch"
    return {"risk":"bounded-local" if allowed else "unapproved","recommendation":"request-policy-check" if allowed else "escalate"}
