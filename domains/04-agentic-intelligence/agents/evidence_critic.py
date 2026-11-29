from oncall.providers import validate_diagnosis

def run(hypothesis,evidence):
    if not hypothesis: raise ValueError("No supported hypothesis")
    proposal={**hypothesis,"proposed_fix":hypothesis.get("proposed_fix","Restore optional quantity default")}
    validated=validate_diagnosis(proposal,evidence)
    return {**hypothesis,**validated,"critic":"Citations exist; reproducible contract still required"}
