import importlib
import json
from unittest.mock import patch
import pytest
from oncall import orchestrator as orch

api = importlib.import_module("apps.public-api.main")


@pytest.fixture
def run(tmp_path,monkeypatch):
    monkeypatch.setattr(api,"RUNS",tmp_path)
    monkeypatch.setattr(api,"STATE",{"incident":None,"busy":False})
    monkeypatch.setattr(orch.gateway,"_COOLDOWNS",{})
    monkeypatch.setenv("GEMINI_API_KEY","local-mock")
    monkeypatch.setenv("GEMINI_FREE_PROJECT_CONFIRMED","true")
    monkeypatch.setenv("GEMINI_MODEL","gemini-3.5-flash-lite")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL","gemini-3.1-flash-lite")
    def perform(responses, fallback=True, switch=True, provider="gemini"):
        calls=[]
        def fake(url,headers,payload):
            calls.append(url.split("models/")[1].split(":")[0])
            value=responses[len(calls)-1]
            if isinstance(value,int):
                raise orch.gateway.AIError(f"Provider HTTP {value}; check model access, quota or backend")
            return {"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":json.dumps(value)}]}}]}
        body=api.IncidentRun(provider=provider,consent_external=True,sandbox="local",
                             allow_fixture_fallback=fallback,allow_gemini_switch=switch)
        with patch.object(orch.gateway,"transport",fake):
            api.incident_worker(body)
        return api.STATE["incident"], calls
    return perform


diagnosis=dict(suspected_cause="Missing optional quantity",proposed_fix="Use one as the default",
               next_check="Run the contract with an omitted quantity",evidence_ref="R001")
edit=dict(summary="Default omitted quantity to one",evidence_ids=["SOURCE","ISSUE"],
          before='quantity = item["quantity"]',after='quantity = item.get("quantity", 1)')


@pytest.mark.parametrize("stage",["diagnosis","patch"])
def test_alternate_recovery(run,stage):
    result,calls=run([503,diagnosis,edit] if stage=="diagnosis" else [diagnosis,503,edit])
    assert result["provider_switch"]["step"]==stage
    assert len(calls)==3 and calls[0]!=calls[-1]
    assert result["repair"]["patch_provider"]=="gemini-alt"
    assert "fallback_reason" not in result
    assert result["status"]=="RESOLVED" and result["proof_recomputed"]["decision"]=="PASS"


def test_both_unavailable(run):
    result,calls=run([503,503],provider="gemini-alt")
    assert len(set(calls))==len(calls)==2
    assert result["status"]=="RESOLVED" and "503" in result["fallback_reason"]
    assert result["repair"]["patch_provider"]=="deterministic-fixture"
    assert result["proof_integrity"]["valid"] and result["proof_recomputed"]["decision"]=="PASS"


def test_strict_preserves_actual_failure(run):
    result,calls=run([503],fallback=False,switch=False)
    assert len(calls)==1 and result["status"]=="ESCALATED"
    assert "503" in result["error"] and not result.get("repair")


@pytest.mark.parametrize("code",[401,403,429])
def test_key_rejection_never_tries_other_model(run,code):
    result,calls=run([code],fallback=False)
    assert len(calls)==1 and "provider_switch" not in result
    assert result["status"]=="ESCALATED"
