from packages.domain_loader import domain
normalize=domain("domains.01-observability.signal-normalizer.engine").normalize

def ingest_alert(raw):
    event=normalize(raw)
    if event["status"]<500: return None
    return {**event,"kind":"server_error"}
