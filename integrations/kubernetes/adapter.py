def deployment_status(document):
    spec=document.get("spec",{}); status=document.get("status",{}); meta=document.get("metadata",{})
    return {"name":meta.get("name"),"namespace":meta.get("namespace"),"desired":spec.get("replicas",1),"ready":status.get("readyReplicas",0),"generation_current":status.get("observedGeneration")==meta.get("generation")}
