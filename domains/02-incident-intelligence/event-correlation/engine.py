from collections import defaultdict

def correlate(events):
    groups=defaultdict(list)
    for e in events: groups[(e["service"],e.get("kind","signal"))].append(e)
    return [{"service":k[0],"kind":k[1],"count":len(v),"events":v} for k,v in sorted(groups.items())]
