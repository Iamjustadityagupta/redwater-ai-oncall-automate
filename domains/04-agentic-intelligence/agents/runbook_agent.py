def run(hypothesis):
    if "quantity" not in hypothesis.get("suspected_cause","").lower(): return None
    return {"id":"checkout-default-quantity","scope":"bundled fixture only","steps":["reproduce contract failure","restore default","run protected contract","canary","verify"]}
