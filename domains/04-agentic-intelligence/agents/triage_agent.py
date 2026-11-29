from packages.domain_loader import domain
severity=domain("domains.02-incident-intelligence.severity-classification.engine").severity

def run(windows):
    rate=windows[-1]["error_rate"] if windows else None
    return {"severity":severity(rate,1),"observed_error_rate":rate}
