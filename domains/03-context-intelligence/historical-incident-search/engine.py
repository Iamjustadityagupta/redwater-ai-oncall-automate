import json
from pathlib import Path

def search(root, query, limit=20):
    terms=query.lower().split(); matches=[]
    for path in Path(root).glob("*/incident.json"):
        if path.is_symlink() or path.stat().st_size>2*1024*1024: continue
        try: obj=json.loads(path.read_text())
        except (OSError,ValueError): continue
        text=json.dumps(obj.get("diagnosis",{})).lower(); score=sum(t in text for t in terms)
        if score: matches.append((score,obj.get("id"),obj.get("status")))
    return [{"score":s,"id":i,"status":t} for s,i,t in sorted(matches,reverse=True)[:limit]]
