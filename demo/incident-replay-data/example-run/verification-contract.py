"""Trusted regression contract, outside the candidate workspace."""
import importlib.util
import json
import sys


def verify(path):
    spec = importlib.util.spec_from_file_location("candidate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return check_module(module)


def check_module(module):
    cases = [
        ({"items": [{"unit_price_cents": 250}]}, 250),
        ({"items": [{"unit_price_cents": 250, "quantity": 3}]}, 750),
        ({"items": [{"unit_price_cents": 250}, {"unit_price_cents": 100, "quantity": 2}]}, 450),
        ({"items": [{"unit_price_cents": 0}]}, 0),
    ]
    for payload, expected in cases:
        actual = module.checkout(payload)
        if actual != {"total_cents": expected, "currency": "INR"}:
            raise AssertionError(f"Checkout contract mismatch: {actual}")
    for payload in ({"items": []}, {"items": [{"unit_price_cents": -1}]},
                    {"items": [{"unit_price_cents": 10, "quantity": 0}]},
                    {"items": [{"unit_price_cents": 10, "quantity": True}]}):
        try:
            module.checkout(payload)
        except ValueError:
            continue
        raise AssertionError("Invalid request accepted")
    return {"passed": True, "cases": 8}


if __name__ == "__main__":
    try:
        print(json.dumps(verify(sys.argv[1])))
    except Exception as exc:
        print(json.dumps({"passed": False, "error": f"{type(exc).__name__}: {exc}"}))
        sys.exit(1)
