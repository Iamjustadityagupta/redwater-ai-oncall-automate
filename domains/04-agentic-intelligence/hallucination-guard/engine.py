def validate_citations(ids, records):
    known={r["id"] for r in records}
    return bool(ids) and all(isinstance(i,str) and i in known for i in ids)
