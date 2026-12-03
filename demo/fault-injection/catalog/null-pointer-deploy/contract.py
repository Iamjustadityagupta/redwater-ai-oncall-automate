import sys
sys.path.insert(0, sys.argv[1])
from app import process

try:
    assert process({"items": [{"unit_price_cents": 250}]}) == {"total_cents": 250, "currency": "INR"}
    assert process({"items": [{"unit_price_cents": 250, "quantity": 3}]}) == {"total_cents": 750, "currency": "INR"}
    for bad in ({"items": []}, {"items": [{"unit_price_cents": -1}]}, {"items": [{"unit_price_cents": 10, "quantity": True}]}):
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
