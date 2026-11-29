import os,secrets,importlib
import uvicorn
if __name__=="__main__":
    from packages.local_config import load_local_env
    load_local_env()
    os.environ.setdefault("AEGIS_API_TOKEN",secrets.token_urlsafe(32))
    if not os.getenv("AEGIS_API_TOKEN"): raise SystemExit("AEGIS_API_TOKEN must be nonempty")
    print("Local API token:",os.environ["AEGIS_API_TOKEN"],flush=True)
    uvicorn.run(importlib.import_module("apps.public-api.main").app,host="127.0.0.1",port=8000)
