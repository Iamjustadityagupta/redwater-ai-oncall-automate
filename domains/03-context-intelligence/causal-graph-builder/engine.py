def build(evidence):
    """Observations and hypotheses are distinguished; links are not causal proof."""
    nodes=[{"id":e["id"],"label":e["path"],"kind":"observation"} for e in evidence["records"]]
    known={n["id"] for n in nodes}; edges=[]
    if {"E1","E2","E3"}<=known:
        nodes.append({"id":"H1","label":"Missing quantity regression","kind":"hypothesis"})
        edges=[{"source":i,"target":"H1","relation":"supports"} for i in ("E1","E2","E3")]
    return {"nodes":nodes,"edges":edges,"notice":"Hypothesis links are not proof of causation"}
