import sys
sys.path.insert(0, sys.argv[1])
from app import process

try:
    assert process({"items": [{"unit_price_cents": 250}]}) == {"total_cents": 250, "currency": "INR"}
    assert process({"items": [{"unit_price_cents": 250, "quantity": 3}]}) == {"total_cents": 750, "currency": "INR"}
    # Mixed baskets catch hard-coded totals and quantity defaults applied to all rows.
    for price in (0, 1, 379, 99999):
        for count in (1, 2, 17):
            basket = [{"unit_price_cents": price}, {"unit_price_cents": 29, "quantity": count}]
            for order in (basket, basket[::-1]):
                assert process({"items": order}) == {"total_cents": price + 29 * count, "currency": "INR"}
    for quantity in (False, 0, -1, None, 1.5, "2"):
        try:
            process({"items": [{"unit_price_cents": 9, "quantity": quantity}]})
        except ValueError:
            continue
        raise AssertionError("Invalid quantity accepted")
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
