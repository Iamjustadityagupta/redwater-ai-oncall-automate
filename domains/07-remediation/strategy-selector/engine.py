def select(plan):
    if plan.get("strategy")=="known-fixture-patch" and plan.get("scope")=="local-staging": return "known-runbook"
    return "human-review"
