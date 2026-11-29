def retrieve(query,runbooks):
    terms=set(query.lower().split()); return sorted(runbooks,key=lambda r:len(terms&set(r["description"].lower().split())),reverse=True)
