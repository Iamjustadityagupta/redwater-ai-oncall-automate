from datetime import datetime

def deployment(service, revision, timestamp):
    if not service or not revision or datetime.fromisoformat(timestamp.replace("Z","+00:00")).tzinfo is None: raise ValueError("invalid deployment")
    return {"kind":"deployment","service":service,"revision":revision,"timestamp":timestamp}
