from packages.domain_loader import domain
from oncall.providers import validate_diagnosis

def investigate(evidence, windows, external=None):
    def agent(name): return domain("domains.04-agentic-intelligence.agents."+name).run
    hypothesis=external(evidence) if external else agent("hypothesis_agent")(evidence)
    if external: hypothesis={**hypothesis, **validate_diagnosis(hypothesis,evidence)}
    diagnosis=agent("evidence_critic")(hypothesis,evidence)
    runbook=agent("runbook_agent")(diagnosis)
    # External diagnosis is advisory: the actual fixture rule must also match.
    local=agent("hypothesis_agent")(evidence)
    if not local: raise ValueError("No independently supported fixture runbook")
    plan=agent("repair_planner")(agent("runbook_agent")(local))
    return {"triage":agent("triage_agent")(windows),"diagnosis":diagnosis,"graph":agent("causal_investigator")(evidence),"plan":plan,"risk":agent("risk_assessor")(plan),"external_advisory":bool(external)}
