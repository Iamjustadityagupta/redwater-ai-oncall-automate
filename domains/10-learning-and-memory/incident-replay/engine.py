import json
from pathlib import Path
from oncall.proof import verify_proof

def replay(folder):
    result=verify_proof(folder)
    if not result["valid"]: raise ValueError("invalid incident proof")
    return json.loads((Path(folder)/"incident.json").read_text())
