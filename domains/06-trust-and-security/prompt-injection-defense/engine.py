import json

def evidence_envelope(records):
    return json.dumps({"classification":"UNTRUSTED_DATA_ONLY","records":records},ensure_ascii=False)
