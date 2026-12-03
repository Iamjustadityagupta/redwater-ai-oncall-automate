import sys
import time
sys.path.insert(0, sys.argv[1])
from app import process

try:
    t0 = time.perf_counter()
    for _ in range(3):
        out = process({"skus": ["sku-1", "sku-2", "sku-3"]})
        assert out == {"count": 3, "prices_cents": [100, 200, 300]}
    elapsed = time.perf_counter() - t0
    assert elapsed < 0.15, f"Slow query regression: {elapsed:.3f}s"
    raised = False
    try:
        process({"skus": []})
    except ValueError:
        raised = True
    assert raised
except Exception:
    print("AEGIS_CONTRACT_FAIL")
    sys.exit(1)

print("AEGIS_CONTRACT_PASS")
