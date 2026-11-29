def run(runbook):
    if not runbook: raise ValueError("No approved runbook")
    return {"strategy":"known-fixture-patch","target":"app.py","scope":"local-staging","runbook":runbook["id"]}
