def topology(spans):
    graph={}
    for span in spans:
        caller, callee=span.get("caller"),span.get("callee")
        if caller and callee: graph.setdefault(caller,set()).add(callee); graph.setdefault(callee,set())
    return {k:sorted(v) for k,v in graph.items()}
