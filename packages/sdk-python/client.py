import json, urllib.request
class Client:
    def __init__(self,token,base="http://127.0.0.1:8000/v1"):
        if base not in {"http://127.0.0.1:8000/v1","http://localhost:8000/v1"}: raise ValueError("local endpoints only")
        self.base=base; self.token=token
    def _request(self,path,body=None):
        req=urllib.request.Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,headers={"Authorization":"Bearer "+self.token,"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=10) as res: return json.load(res)
    def state(self): return self._request("/state")
    def run(self,scenario="repair"): return self._request("/runs",{"scenario":scenario})
    def history(self): return self._request("/history")
