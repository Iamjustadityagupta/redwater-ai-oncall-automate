import json
from oncall.evidence import redact

def parse_jsonl(lines, limit=10000):
    for i,line in enumerate(lines):
        if i>=limit: break
        if len(line)>65536: continue
        try: row=json.loads(line)
        except (ValueError, TypeError): continue
        if isinstance(row,dict): yield json.loads(redact(json.dumps(row)))
