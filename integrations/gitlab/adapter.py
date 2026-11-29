def parse_push(payload):
    if payload.get("object_kind")!="push": raise ValueError("Expected push event")
    return {"provider":"gitlab","repository":payload["project"]["path_with_namespace"],"before":payload["before"],"after":payload["after"]}
