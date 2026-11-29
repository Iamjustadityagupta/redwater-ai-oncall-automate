import sys
sys.path.insert(0,sys.argv[1])
from cart import total
try:
    assert total(8,3)==24
    assert total(5,0)==0
    assert total(2,7)==14
except AssertionError:
    print('AEGIS_CONTRACT_FAIL'); sys.exit(1)
print('AEGIS_CONTRACT_PASS')
