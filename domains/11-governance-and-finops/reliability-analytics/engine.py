def summarize(incidents):
    rows=list(incidents); resolved=[x for x in rows if x.get("status")=="RESOLVED"]
    times=[x["elapsed_seconds"] for x in resolved if "elapsed_seconds" in x]
    return {"incidents":len(rows),"resolved":len(resolved),"mean_demo_duration_seconds":sum(times)/len(times) if times else None}
