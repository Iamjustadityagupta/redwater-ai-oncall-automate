def parse_push(payload):
    repo=payload["repository"]["full_name"]
    return {"provider":"github","repository":repo,"before":payload["before"],"after":payload["after"],"ref":payload["ref"]}
