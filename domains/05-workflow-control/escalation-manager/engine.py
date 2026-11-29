def escalation(incident_id, reason, severity="SEV2"):
    return {"incident_id":incident_id,"reason":reason,"severity":severity,"action":"human_review","automatic_deployment":False}
