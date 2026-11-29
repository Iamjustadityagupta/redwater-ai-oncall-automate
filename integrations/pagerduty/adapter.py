def event(payload):
    rows=payload.get("messages",[])
    return [{"event":x.get("event"),"incident_id":x.get("incident",{}).get("id")} for x in rows]
