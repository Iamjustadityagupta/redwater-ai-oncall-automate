def run(evidence):
    records=evidence["records"]
    logs=[r for r in records if r["path"].endswith("failure.jsonl") and "KeyError: 'quantity'" in r["text"]]
    source=[r for r in records if r["path"].endswith("app.py") and 'item["quantity"]' in r["text"]]
    changes=[r for r in records if r["path"].endswith("recent-change.txt") and 'item.get("quantity", 1)' in r["text"]]
    if not (logs and source and changes): return None
    return {"suspected_cause":"Bad deployment replaced optional quantity default with required dictionary lookup","evidence_ids":[logs[0]["id"],source[0]["id"],changes[0]["id"]],"next_check":"Run protected checkout contract against affected version","provider":"deterministic evidence rule"}
