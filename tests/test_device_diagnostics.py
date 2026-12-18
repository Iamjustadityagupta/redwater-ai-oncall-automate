import base64
import importlib
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient
from oncall.diagnostics import diagnostics

api = importlib.import_module("apps.public-api.main")
headers = {"Authorization": "Bearer " + api.TOKEN}


@pytest.mark.parametrize("name,content,platform,signal", [
    ("windows.wer", "EventType=APPCRASH\nException Code: 0xc0000005", "Windows", "Native crash"),
    ("mac.crash", "OS Version: Mac OS X\nException Type: EXC_BAD_ACCESS", "macOS", "Native crash"),
    ("ios.ips", '{"os_version":"iPhone OS 18.0"}\n{"exception":{"type":"EXC_CRASH","signal":"SIGABRT"}}', "iOS", "Native crash"),
    ("app.logcat", "AndroidRuntime: java.lang.NullPointerException\n at x(Main.kt:3)", "Android", "Unexpected null"),
    ("sample.log","KeyError: password=hunter2", "Unspecified","Missing field"),
])
def test_platform_report(name,content,platform,signal):
    result=diagnostics([dict(name=name,text=content)])
    assert result["reports"][0]["platform"] == platform
    assert signal in {row["signal"] for row in result["signals"]}
    assert "hunter2" not in json.dumps(result)


def test_group_and_limit():
    result=diagnostics([dict(name="a.txt",text="TimeoutError\n"*7),dict(name="b.log",text="TimeoutError")],"macOS")
    assert result["hits"] == 8 and len(result["signals"]) == 1
    assert len(result["signals"][0]["examples"]) == 4
    assert diagnostics([dict(name="x.txt", text="a"*18000)])["limited"]


def test_report_api():
    with TestClient(api.app) as client:
        url="/v1/diagnostics"
        assert client.post(url,json={}).status_code == 401
        for bad in [[],[dict(name="../test.log",text="test")],[dict(name="a.log",text="\x00")],
                    [dict(name="a.log",text="a"*(2*1024**2+1))]]:
            assert client.post(url,json={"files":bad},headers=headers).status_code == 400
        r=client.post(url,json={"files":[dict(name="a.log",text="all good")]},headers=headers)
        assert r.status_code == 200 and r.json()["hits"] == 0


@pytest.mark.parametrize("duplicate", [False,True])
def test_zip_lint_and_correlate(duplicate):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as z:
        z.writestr("src/main.py","def f():\n    return unknown_name\n")
        z.writestr("src/Main.kt","//line one\n//line two")
        if duplicate:
            z.writestr("other/Main.kt","1\n2")
        z.writestr("device.logcat","AndroidRuntime: NullPointerException\n at x(Main.kt:2)")
    with TestClient(api.app) as client:
        r=client.post("/v1/repository-scan",headers=headers,json={
            "name":"app.zip","base64":base64.b64encode(buf.getvalue()).decode()})
    assert r.status_code==200,r.text
    result=r.json()
    assert result["quality"]["findings"][0]["rule"]=="UndefinedName"
    example=result["crashes"]["signals"][0]["examples"][0]
    assert example.get("match")== (None if duplicate else "src/Main.kt")
    assert example["line"]==1 and example["source_line"]==2


def test_model_inventory_authenticated(monkeypatch):
    monkeypatch.setattr(api.gateway, "probe_local", lambda:{"ollama":{"state":"MODEL_LISTED"}})
    with TestClient(api.app) as client:
        assert client.get("/v1/ai/local-inventory").status_code == 401
        assert client.get("/v1/ai/local-inventory",headers=headers).json()["ollama"]["state"] == "MODEL_LISTED"


def test_typescript_syntax():
    from pathlib import Path
    import shutil
    from oncall.repository import Source
    from oncall.diagnostics import web_syntax
    if not shutil.which("node") or not Path("apps/command-center/node_modules/typescript").is_dir():
        pytest.skip("Install dashboard dependencies for TypeScript parser")
    r = web_syntax([Source("src/app.ts","const x = ;",""),Source("ok.jsx","const x = <p/>;","")])
    assert r["checked"]==2 and r["total"]==1
    assert r["findings"][0]["path"]=="src/app.ts"


def test_automatic_fallback_only_for_model_failure(tmp_path,monkeypatch):
    from oncall import orchestrator as orch
    scenario=orch.load_scenario("division-zero-crash")
    def unavailable(*args,**kwargs):
        raise orch.gateway.AIError("private provider detail")
    monkeypatch.setattr(orch.b68,"prepare",unavailable)
    # Auto now checks source rules first. A recognized edit never contacts the model.
    local=orch._prepare_proposal(scenario,tmp_path/"recognized",provider="auto")
    assert local["attempts"] == [] and local["ai"]["provider"] == "source-rewrite"
    original = orch.synthesize
    def miss_first(source):
        monkeypatch.setattr(orch, "synthesize", original)
        raise ValueError("unrecognized")
    monkeypatch.setattr(orch, "synthesize", miss_first)
    result=orch._prepare_proposal(scenario,tmp_path/"fallback",provider="auto")
    assert result["attempts"][0]["status"]=="FALLBACK"
    assert "private provider detail" not in json.dumps(result)
    def io_failure(*args,**kwargs):
        raise OSError("disk write failed")
    monkeypatch.setattr(orch.b68,"prepare",io_failure)
    monkeypatch.setattr(orch, "synthesize", miss_first)
    with pytest.raises(OSError):
        orch._prepare_proposal(scenario,tmp_path/"blocked",provider="auto")
