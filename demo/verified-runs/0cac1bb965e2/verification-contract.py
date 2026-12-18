import sys
sys.path.insert(0, sys.argv[1])
from app import process

try:
    assert process({"orders_cents": []}) == {"count": 0, "total_cents": 0, "avg_cents": 0}
    assert process({"orders_cents": [400, 600]}) == {"count": 2, "total_cents": 1000, "avg_cents": 500}
    for bad in ({"orders_cents": [-5]}, {"orders_cents": [True]}, {"orders_cents": "bad"}):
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
