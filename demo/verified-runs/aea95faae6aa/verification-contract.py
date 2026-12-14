import sys
sys.path.insert(0, sys.argv[1])
from app import process

try:
    assert process({"subtotal_cents": 10000}) == {"subtotal_cents": 10000, "tax_cents": 800, "total_cents": 10800}
    assert process({"subtotal_cents": 0}) == {"subtotal_cents": 0, "tax_cents": 0, "total_cents": 0}
    for bad in ({"subtotal_cents": -1}, {"subtotal_cents": True}, {}):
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
