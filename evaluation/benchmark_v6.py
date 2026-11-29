"""Reproducible local synthetic benchmark. No target code execution."""
import io
import json
from pathlib import Path
import statistics
import sys
import time
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from oncall.repository import scan
from oncall import intelligence


def run():
    sample=Path(__file__).resolve().parents[1]/'demo'/'singularity-sample'
    baseline,_=scan(sample); deep,_=scan(sample,deep=True)
    blob=io.BytesIO()
    with zipfile.ZipFile(blob,'w') as z:
        for i in range(80):
            z.writestr(f'mod{i}.py','\n'.join(f'def f{i}_{j}(x):\n    return x + {j}' for j in range(40)))
    data=blob.getvalue()
    def measure(deep=False,cold=False):
        if cold:
            with intelligence._lock: intelligence._cache.clear(); intelligence._order.clear()
        start=time.perf_counter(); r,_=scan(data,deep=deep); elapsed=(time.perf_counter()-start)*1000
        return elapsed,r.get('intelligence',{})
    standard=[measure()[0] for _ in range(5)]
    cold=[measure(True,True)[0] for _ in range(5)]
    warm=[measure(True)[0] for _ in range(5)]
    _,warm_report=measure(True)
    return {'fixture':{'files':baseline['files_scanned'],'legacy_findings':len(baseline['findings']),'deep_additional_findings':len(deep['intelligence']['additional_findings']),'mapped_import_edges':len(deep['intelligence']['import_edges']),'call_candidates':len(deep['intelligence']['call_candidates'])},'synthetic_repository':{'files':80,'functions_per_file':40,'repetitions':5,'legacy_scan_median_ms':round(statistics.median(standard),3),'deep_cold_median_ms':round(statistics.median(cold),3),'deep_warm_median_ms':round(statistics.median(warm),3),'deep_warm_cache_hits':warm_report['coverage']['cache_hits'],'deep_cold_over_warm':round(statistics.median(cold)/statistics.median(warm),3)},'notice':'Legacy scan is the preserved V5 path in V6, not a separately timed V4 binary. Deep scanning adds work. Process-local cache only. Synthetic microbenchmark, not general bug accuracy or 10,000x performance.'}

if __name__=='__main__': print(json.dumps(run(),indent=2))
