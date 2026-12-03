def message(incident):
    """Build a concise, secret-free Slack incident summary payload."""
    parts = [f"Aegis incident `{incident['id']}` ({incident.get('scenario_id', 'checkout')}): *{incident['status']}*"]
    cause = (incident.get("diagnosis") or {}).get("suspected_cause")
    if isinstance(cause, str) and cause:
        parts.append(f"Root cause: {cause[:180]}")
    pr = (incident.get("sponsor_receipts") or {}).get("github") or {}
    if isinstance(pr, dict) and pr.get("url"):
        parts.append(f"Draft PR: {pr['url']}")
    if incident.get("elapsed_seconds") is not None:
        parts.append(f"Duration: {incident['elapsed_seconds']}s")
    return {"text": " | ".join(parts), "unfurl_links": False, "unfurl_media": False}
