def episode(incident):
    return {"id":incident["id"],"status":incident["status"],"diagnosis":incident.get("diagnosis"),"recovery_decision":incident.get("recovery_proof",{}).get("decision")}
