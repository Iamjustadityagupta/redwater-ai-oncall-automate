import os

def credential(name, scope):
    allowed={"gemini-diagnosis":{"GEMINI_API_KEY"},"github-read":{"GITHUB_READ_TOKEN"}}
    if name not in allowed.get(scope,set()): raise PermissionError("credential scope denied")
    value=os.environ.get(name)
    if not value: raise RuntimeError("credential not configured")
    return value
