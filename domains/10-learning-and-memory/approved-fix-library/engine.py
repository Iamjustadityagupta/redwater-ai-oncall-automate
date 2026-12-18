def eligible(incident):
    return (incident.get("status") == "RESOLVED"
            and incident.get("after_tests", {}).get("passed") is True
            and incident.get("replay", {}).get("passed") is True
            and incident.get("recovery_proof", {}).get("passed") is True
            and incident.get("reference_proof", {}).get("passed") is True
            and incident.get("policy_decision", {}).get("allowed") is True)
