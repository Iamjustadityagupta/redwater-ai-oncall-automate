import sys
sys.path.insert(0, sys.argv[1])
import app

try:
    app._CACHE.clear()
    for i in range(100):
        res = app.process({"session_id": f"s-{i}", "user": "u"})
        assert res["cached"] is True
    assert len(app._CACHE) <= 64
    raised = False
    try:
        app.process({"session_id": ""})
    except ValueError:
        raised = True
    assert raised
except Exception:
    print("AEGIS_CONTRACT_FAIL")
    sys.exit(1)

print("AEGIS_CONTRACT_PASS")
