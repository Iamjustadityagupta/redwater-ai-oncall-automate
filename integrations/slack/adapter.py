def message(incident):
    return {"text":f"Aegis local incident {incident['id']}: {incident['status']}","unfurl_links":False,"unfurl_media":False}
