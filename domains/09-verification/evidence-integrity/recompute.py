"""Recalculate the recorded demo canary measurements from raw probe samples."""
import json, math
from pathlib import Path
from oncall.proof import verify_proof
from oncall.policy import recovery_gate
from oncall.replay_gate import verify_pipeline

def recalculate(folder):
    folder=Path(folder)
    integrity=verify_proof(folder)
    if not integrity["valid"]: return {"valid":False,"reason":"integrity failed","integrity":integrity}
    try:
        incident=json.loads((folder/"incident.json").read_text(encoding="utf-8"))
        manifest=json.loads((folder/"proof-manifest.json").read_text(encoding="utf-8"))
        if "canary-samples.json" not in manifest["files"]: return {"valid":False,"reason":"No sealed canary samples"}
        verify_pipeline(folder, incident, manifest["files"])
        data=json.loads((folder/"canary-samples.json").read_text(encoding="utf-8"))
        budget = incident.get("latency_budget_ms", 200.0)
        if type(budget) not in (float, int) or not math.isfinite(budget) or budget <= 0:
            raise ValueError("Invalid latency budget")
        if data["candidate_share"] != 0.2 or incident["canary"]["candidate_share"] != 0.2:
            raise ValueError("Recorded traffic share mismatch")
        if data["candidate"]["observation_seconds"] != data["reference"]["observation_seconds"]:
            raise ValueError("Observation windows differ")

        def summary(name):
            rows = data["raw_samples"][name]
            if not isinstance(rows, list) or not 1 <= len(rows) <= 100_000:
                raise ValueError("Invalid sample count")
            for row in rows:
                status, correct, latency = row["status"], row["correct_total"], row["latency_ms"]
                if (type(status) is not int or not 100 <= status <= 599
                        or type(correct) is not bool or (correct and status != 200)
                        or type(latency) not in (int, float) or not math.isfinite(latency) or latency < 0):
                    raise ValueError("Invalid probe")
            elapsed = data[name]["observation_seconds"]
            if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed <= 0:
                raise ValueError("Invalid observation window")
            count = len(rows)
            errors = sum(row["status"] >= 500 for row in rows)
            correct = sum(row["correct_total"] for row in rows)
            ordered = sorted(row["latency_ms"] for row in rows)
            metrics = {
                "requests": count, "server_errors": errors, "correct_responses": correct,
                "error_rate": errors / count, "latency_samples": count,
                "p95_latency_ms": ordered[math.ceil(.95 * count) - 1],
                "observation_seconds": elapsed,
            }
            if "latency_budget_ms" in incident:
                metrics["failed_assertions"] = count - correct
            return metrics

        candidate,reference=summary("candidate"),summary("reference")
        for name,value in (("candidate",candidate),("reference",reference)):
            for key,number in value.items():
                if any(type(record.get(key)) != type(number) or record[key] != number for record in (data[name], incident["canary"][name])): raise ValueError("recorded aggregate mismatch")
        if len(data["raw_samples"]["reference"])!=4*len(data["raw_samples"]["candidate"]): raise ValueError("traffic share mismatch")
        if any(incident["recovery"].get(k)!=v for k,v in candidate.items()): raise ValueError("recovery aggregate mismatch")
        gate=recovery_gate(incident["after_tests"],candidate,baseline=reference,latency_limit_ms=budget)
        ref_gate=recovery_gate(incident["after_tests"],reference,latency_limit_ms=budget)
        decision=gate["decision"]
        if decision=="PASS" and ref_gate["decision"]!="PASS": decision="INCONCLUSIVE"
        if decision!=incident["recovery_proof"]["decision"]: raise ValueError("gate decision mismatch")
        if incident.get("status")=="RESOLVED" and (decision!="PASS" or incident.get("postdeploy_fault_injected")): raise ValueError("invalid resolved state")
        if "latency_budget_ms" in incident:
            if incident.get("scenario_id"):
                scenario = incident["scenario_id"]
                catalog = Path(__file__).resolve().parents[3] / "demo/fault-injection/catalog"
                if scenario not in {d.name for d in catalog.iterdir() if d.is_dir()}:
                    raise ValueError("Unknown policy")
                policy = json.loads((catalog / scenario / "scenario.json").read_text(encoding="utf-8"))
                if budget != policy["latency_budget_ms"]:
                    raise ValueError("Scenario latency policy mismatch")
            if "observations" in incident.get("diagnosis", {}):
                if "observations.txt" not in manifest["files"] or (folder / "observations.txt").read_text(
                        encoding="utf-8").splitlines() != incident["diagnosis"]["observations"]:
                    raise ValueError("Diagnosis telemetry mismatch")
            if "proposal/verification.json" in manifest["files"]:
                receipt = json.loads((folder / "proposal/verification.json").read_text(encoding="utf-8"))
                if any(receipt.get(key) != incident["after_tests"].get(key)
                       for key in ("baseline", "candidate", "status")):
                    raise ValueError("Contract receipt mismatch")
            if "repair.diff" not in manifest["files"]:
                raise ValueError("Missing repair diff")
            if (folder / "repair.diff").read_text(encoding="utf-8") != incident["repair"]["diff"]:
                raise ValueError("Patch preview mismatch")
            required = {"verification-contract.py", "candidate/app.py", "proposal/candidate/app.py", "repair.diff"}
            if not required.issubset(manifest["files"]):
                raise ValueError("Unsealed repair inputs")
            for name in ("candidate/app.py", "proposal/candidate/app.py"):
                if manifest["files"][name] != incident["repair"]["candidate_sha256"]:
                    raise ValueError("Candidate digest mismatch")
            if manifest["files"]["verification-contract.py"] != incident["verification_contract_sha256"]:
                raise ValueError("Contract digest mismatch")
            if decision != gate["decision"]:
                gate.update(decision=decision, passed=False, action="Reference failed; investigate environment")
            if incident["recovery_proof"] != gate or incident["reference_proof"] != ref_gate:
                raise ValueError("Recorded gates differ from recomputed gates")
            if incident["status"] == "ROLLED_BACK":
                if "rollback-samples.json" not in manifest["files"]:
                    raise ValueError("Missing sealed rollback samples")
                data["raw_samples"]["rollback"] = json.loads((folder/"rollback-samples.json").read_text(encoding="utf-8"))
                data["rollback"] = incident["rollback"]
                restored = summary("rollback")
                if (restored["requests"] != 10 or restored["correct_responses"] != 10
                        or restored["p95_latency_ms"] > budget or decision != "FAIL"
                        or any(incident["rollback"].get(k) != v for k,v in restored.items())):
                    raise ValueError("Rollback evidence inconsistent")
        return {"valid":True,"latency_budget_ms":budget,"decision":decision,"status":incident["status"],"notice":"Recomputed from recorded samples and recorded elapsed time; does not authenticate the source or rerun tests."}
    except (KeyError,ValueError,SyntaxError,TypeError,OSError,IndexError,AttributeError,OverflowError,RecursionError) as exc:
        return {"valid":False,"reason":str(exc)}
