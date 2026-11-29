"""Recalculate the recorded demo canary measurements from raw probe samples."""
import json, math
from pathlib import Path
from oncall.proof import verify_proof
from oncall.policy import recovery_gate

def recalculate(folder):
    folder=Path(folder)
    integrity=verify_proof(folder)
    if not integrity["valid"]: return {"valid":False,"reason":"integrity failed","integrity":integrity}
    try:
        incident=json.loads((folder/"incident.json").read_text())
        manifest=json.loads((folder/"proof-manifest.json").read_text())
        if "canary-samples.json" not in manifest["files"]: return {"valid":False,"reason":"No sealed canary samples"}
        data=json.loads((folder/"canary-samples.json").read_text())
        def summary(name):
            rows=data["raw_samples"][name]
            if not isinstance(rows,list) or not rows or len(rows)>100000: raise ValueError("invalid samples")
            for row in rows:
                if type(row["status"]) is not int or not 100<=row["status"]<=599 or type(row["correct_total"]) is not bool or type(row["latency_ms"]) not in (int,float) or not math.isfinite(row["latency_ms"]) or row["latency_ms"]<0: raise ValueError("invalid sample")
                if row["correct_total"] and row["status"]!=200: raise ValueError("invalid correctness")
            n=len(rows); latencies=sorted(x["latency_ms"] for x in rows); errors=sum(x["status"]>=500 for x in rows)
            return {"requests":n,"server_errors":errors,"correct_responses":sum(x["correct_total"] for x in rows),"error_rate":errors/n,"p95_latency_ms":latencies[math.ceil(.95*n)-1],"latency_samples":n,"observation_seconds":data[name]["observation_seconds"]}
        candidate,reference=summary("candidate"),summary("reference")
        for name,value in (("candidate",candidate),("reference",reference)):
            for key,number in value.items():
                if data[name].get(key)!=number or incident["canary"][name].get(key)!=number: raise ValueError("recorded aggregate mismatch")
        if len(data["raw_samples"]["reference"])!=4*len(data["raw_samples"]["candidate"]): raise ValueError("traffic share mismatch")
        if any(incident["recovery"].get(k)!=v for k,v in candidate.items()): raise ValueError("recovery aggregate mismatch")
        gate=recovery_gate(incident["after_tests"],candidate,baseline=reference)
        ref_gate=recovery_gate(incident["after_tests"],reference)
        decision=gate["decision"]
        if decision=="PASS" and ref_gate["decision"]!="PASS": decision="INCONCLUSIVE"
        if decision!=incident["recovery_proof"]["decision"]: raise ValueError("gate decision mismatch")
        if incident.get("status")=="RESOLVED" and (decision!="PASS" or incident.get("postdeploy_fault_injected")): raise ValueError("invalid resolved state")
        return {"valid":True,"decision":decision,"status":incident["status"],"notice":"Recomputed from recorded samples and recorded elapsed time; does not authenticate the source or rerun tests."}
    except (KeyError,ValueError,TypeError,OSError,IndexError,AttributeError) as exc:
        return {"valid":False,"reason":str(exc)}
