from collections import defaultdict

def group_traces(events):
    groups=defaultdict(list)
    for event in events:
        if event.get("trace_id"): groups[event["trace_id"]].append(event)
    return {k:sorted(v,key=lambda e:e["timestamp"]) for k,v in groups.items()}
