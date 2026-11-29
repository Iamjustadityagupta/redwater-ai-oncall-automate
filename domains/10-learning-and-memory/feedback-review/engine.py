def review(incident_id,reviewer,verdict,comment):
    if verdict not in {"accept","reject","needs-review"} or not reviewer: raise ValueError("invalid review")
    return {"incident_id":incident_id,"reviewer":reviewer,"verdict":verdict,"comment":comment[:4000]}
