from collections import deque

def affected(graph, service):
    """Edges map caller to dependency; walk reverse edges for possible impact."""
    seen={service}; queue=deque([service])
    while queue:
        node=queue.popleft()
        for caller, dependencies in graph.items():
            if node in dependencies and caller not in seen: seen.add(caller); queue.append(caller)
    return sorted(seen)
