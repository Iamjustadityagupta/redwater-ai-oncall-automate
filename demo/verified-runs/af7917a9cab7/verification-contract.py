import sys
sys.path.insert(0, sys.argv[1])
from app import process

try:
    assert process({"lines": [{"amount": 300}, {"amount": 200}]}) == {"sum_cents": 500}
    assert process({"lines": [{"amount": {"cents": 300}}, {"amount": 200}]}) == {"sum_cents": 500}
    for bad in ({"lines": []}, {"lines": [{"amount": -10}]}, {"lines": [{"amount": True}]}):
        raised = False
        try:
            process(bad)
        except ValueError:
            raised = True
        assert raised
except Exception:
    print("AEGIS_CONTRACT_FAIL")
    sys.exit(1)

print("AEGIS_CONTRACT_PASS")
