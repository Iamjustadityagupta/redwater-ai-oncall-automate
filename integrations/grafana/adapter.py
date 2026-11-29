def alerts(payload):
    return [{"fingerprint":a.get("fingerprint"),"status":a.get("status"),"labels":a.get("labels",{}),"starts_at":a.get("startsAt")} for a in payload.get("alerts",[])]
