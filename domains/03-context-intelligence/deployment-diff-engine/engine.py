def compare(before, after):
    return {k:{"before":before.get(k),"after":after.get(k)} for k in sorted(before.keys()|after.keys()) if before.get(k)!=after.get(k)}
